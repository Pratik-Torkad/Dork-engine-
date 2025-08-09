# app.py
import os
import re
import json
import http.client
import streamlit as st
import spacy
from clipboard_component import copy_component

# Must be first
st.set_page_config(page_title="🔍 Smart Dork Generator", layout="centered")

# Load spaCy for parsing
@st.cache_resource
def load_nlp():
    return spacy.load("en_core_web_sm")
nlp = load_nlp()

# RapidAPI credentials
RAPIDAPI_HOST = "cheapest-gpt-4-turbo-gpt-4-vision-chatgpt-openai-ai-api.p.rapidapi.com"
RAPIDAPI_KEY = "e07b5e9b5amshd27a6a2f57e2e48p11d6d4jsne681c6a28ac1"

# Regex patterns
DOMAIN_RE = re.compile(r"\b[\w.-]+\.(?:com|org|net|io|ai)\b", re.I)
RANGE_RE = re.compile(r"(\d+)\s*\.\.\s*(\d+)")
BETWEEN_RE = re.compile(r"between\s+(\d+)\s+and\s+(\d+)")
EXCLUDE_RE = re.compile(r"exclude\s+([\w\.\*-]+)")
ALLIN_RE = re.compile(r"allin(text|title|url):?\s*([\w\s]+)", re.I)
AROUND_RE = re.compile(r"(\w+)\s+around\s*\(?([0-9]+)\)?", re.I)
AUTHOR_RE = re.compile(r"author:?\s*([\w\s]+)", re.I)
BEFORE_RE = re.compile(r"before[: ]+(\d{4}-\d{2}-\d{2})")
AFTER_RE = re.compile(r"after[: ]+(\d{4}-\d{2}-\d{2})")

EXT_MAP = {'pdf':'pdf','excel':'xls','sql':'sql','conf':'conf',
           'html':'html','php':'php','mp4':'mp4','mp3':'mp3'}

# Natural-language to dork parser
def nl_to_dork(phrase: str) -> list[str]:
    low = phrase.lower()
    term = phrase.strip('"')
    # Domain detection
    mdom = DOMAIN_RE.search(low)
    domain = mdom.group(0) if mdom else None
    # Range / numrange
    m = RANGE_RE.search(low) or BETWEEN_RE.search(low)
    if m:
        start, end = m.groups()
        return [f'"{term}" {start}..{end}']
    # Exclusion
    m = EXCLUDE_RE.search(low)
    if m:
        return [f'-site:{m.group(1)}']
    # allintext/title/url
    m = ALLIN_RE.search(low)
    if m:
        return [f'allin{m.group(1)}:{m.group(2).strip()}']
    # AROUND operator
    m = AROUND_RE.search(phrase)
    if m:
        return [f'{m.group(1)} AROUND({m.group(2)})']
    # author
    m = AUTHOR_RE.search(low)
    if m:
        return [f'author:{m.group(1).strip()}']
    # before operator
    m = BEFORE_RE.search(low)
    if m:
        date = m.group(1)
        if domain:
            return [f'before:{date} site:{domain}']
        return [f'before:{date}']
    # after operator
    m = AFTER_RE.search(low)
    if m:
        return [f'after:{m.group(1)}']
    # cache
    if 'cache:' in low or 'cached' in low:
        target = low.split('cache')[-1].strip(': ').strip()
        if domain:
            return [f'cache:{domain}/{target}']
        return [f'cache:{target}']
    # related
    if 'related:' in low or 'similar to' in low:
        if domain:
            return [f'related:{domain}']
    # phonebook
    if 'phonebook:' in low:
        return [f'phonebook:"{low.split("phonebook:")[-1].strip()}"']
    # site constraint
    if domain and 'site:' not in low:
        for k,v in EXT_MAP.items():
            if k in low:
                return [f'site:{domain} filetype:{v}']
        return [f'site:{domain}']
    # filetypes
    for k,v in EXT_MAP.items():
        if k in low:
            return [f'filetype:{v}']
    # Generic fallback
    toks = [t for t in re.findall(r"\w+", term) if t not in ('the','and','of','for','to','in','on')]
    t = ' '.join(toks)
    return [f'inurl:"{t}"', f'intitle:"{t}"']

# AI call via RapidAPI
def ai_generate(prompt: str, count: int) -> list[str]:
    conn = http.client.HTTPSConnection(RAPIDAPI_HOST)
    payload = json.dumps({
        "model": "gpt-4o",
        "messages": [{"role":"user","content":prompt}],
        "max_tokens": 300,
        "temperature": 0
    })
    headers = {
        'x-rapidapi-key': RAPIDAPI_KEY,
        'x-rapidapi-host': RAPIDAPI_HOST,
        'Content-Type': 'application/json'
    }
    conn.request("POST", "/v1/chat/completions", payload, headers)
    res = conn.getresponse()
    data = res.read().decode('utf-8')
    try:
        j = json.loads(data)
        return [ln.strip() for ln in j['choices'][0]['message']['content'].splitlines() if ln.strip()]
    except Exception:
        return []

# Fallback multi-pattern generator
def fallback_multi(phrase: str, count: int) -> list[str]:
    parsed = nl_to_dork(phrase)
    term = phrase.strip('"')
    patterns = parsed.copy()
    # add filetype patterns
    for v in set(EXT_MAP.values()):
        patterns.append(f'"{term}" filetype:{v}')
    # add index patterns
    patterns.append(f'inurl:"{term}"')
    patterns.append(f'intitle:"{term}"')
    # dedupe and limit
    seen = set(); uniq = []
    for p in patterns:
        if p not in seen:
            uniq.append(p); seen.add(p)
    return uniq[:count]

# Main generate
def generate_dorks(phrase: str, count: int = 5) -> list[str]:
    # Parser exact single
    parsed = nl_to_dork(phrase)
    if len(parsed) == 1:
        return parsed
    # AI attempt
    prompt = f"Generate {count} precise Google Dork queries for: {phrase}. One per line."
    ai_res = ai_generate(prompt, count)
    if len(ai_res) >= count:
        return ai_res[:count]
    # Fallback multi-pattern
    return fallback_multi(phrase, count)

# UI
st.title("🔍 Smart Dork Generator")
st.markdown("Enter any natural-language query and get precise dorks.")
phrase = st.text_input("Search for…", placeholder="e.g. Find PDF manuals on example.com")
count = st.slider("Number of queries", 1, 10, 5)

if st.button("Generate Dorks") and phrase:
    with st.spinner("Generating..."):
        dorks = generate_dorks(phrase, count)
    st.subheader(f"{len(dorks)} Queries for '{phrase}'")
    for d in dorks:
        cols = st.columns([0.8, 0.2])
        cols[0].code(d)
        with cols[1]:
            copy_component("Copy", content=d)

st.markdown("---")
st.markdown("Powered by spaCy parsing + RapidAPI GPT fallback")

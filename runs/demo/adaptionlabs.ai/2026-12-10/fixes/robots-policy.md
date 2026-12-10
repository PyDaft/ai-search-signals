# robots.txt by purpose: search, live fetch, training

## https://adaptionlabs.ai/robots.txt

**Before**

```
User-Agent: *
Allow: /
Content-Signal: search=yes, ai-input=yes, ai-train=no
Content-Usage: search=y, ai-use=y, train-ai=n

Host: https://adaptionlabs.ai
Sitemap: https://adaptionlabs.ai/sitemap.xml

```

**After**

```
User-Agent: *
Allow: /
Content-Signal: search=yes, ai-input=yes, ai-train=no
Content-Usage: search=y, ai-use=y, train-ai=n

Host: https://adaptionlabs.ai
Sitemap: https://adaptionlabs.ai/sitemap.xml

# AI search: lets answer engines cite the site
User-agent: OAI-SearchBot
User-agent: Claude-SearchBot
User-agent: PerplexityBot
Allow: /

# Live fetch: a person asked an assistant to open a page
User-agent: ChatGPT-User
User-agent: Claude-User
User-agent: Perplexity-User
Allow: /

# Training: allow or block is the owner's choice (TO CONFIRM)
# User-agent: GPTBot
# User-agent: ClaudeBot
# User-agent: Google-Extended
# User-agent: CCBot
```

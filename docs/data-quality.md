# Is the data real? (the decoy question)


Some posts and scraper listings say Google serves fake "decoy" data to scrapers. We checked on 2026-12-02 by loading the same queries three ways: trendsfetch from a home IP in the Netherlands (Google labelled it `USER_TYPE_SCRAPER`), trends.google.com in a signed-in Chrome on the same network (labelled `USER_TYPE_LEGIT_USER`), and the hosted version on Apify's US IPs. Queries: python, air fryer and coffee (US, past 12 months) and matcha vs tea (GB, past 5 years).

| Data | trendsfetch vs the website (same network) | hosted vs trendsfetch (different networks) |
|---|---|---|
| Interest over time | **identical** (all 53-262 points; only the still-incomplete last period moved between page loads) | 1-2 points apart on average, at most 5 |
| Interest by region | **identical** | at most 4 points apart |
| Related queries, top 25 | 12-19 shared | 16-23 shared |
| Related queries, rising 25 | 4-15 shared | 1-23 shared |

- The odd entries that get called decoys (for example "walmart near me" under python, "hotel booking" and "laptop stand" under air fryer, "sports scores today" under coffee) also appear **on trends.google.com in the signed-in browser**, so they are not something only scrapers get. For air fryer, the signed-in page listed six of them as "Breakout"; trendsfetch's list had none.
- Conclusion: the numbers match the website. Related-query lists, rising ones most of all, are noisy for every viewer and differ between requests. Treat them as hints.


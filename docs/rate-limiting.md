# Rate limiting

An app can ask Cloudflare to refuse a client IP that sends too many requests. It is **off** unless the app
declares `rate_limit` in `config/apps.yaml`; without it, `plan` shows no change.

```yaml
apps:
  shop:
    # ... source, servers, hostnames, access
    rate_limit:
      scope: zone        # zone | app (see below)
      paths: ["/api/"]   # path prefixes to count
      requests: 100      # more than this from one IP in `period` seconds ...
      period: 10         # default 10
      block_for: 10      # ... and it gets HTTP 429 for this long; default 10
```

It needs `slots.ingress: cloudflare`. The API token needs no new permission: `Zone · WAF: Edit` covers it.

## Cloudflare Free plan

The [Free plan](https://developers.cloudflare.com/waf/rate-limiting-rules/) allows:

- **one** rate limiting rule in the zone,
- a 10 second counting period and a 10 second block,
- counting by IP,
- only the path (and verified bot) fields in the rule, **not the hostname**.

So on Free use `scope: zone` with `period: 10` and `block_for: 10`. The rule then counts those paths on **every
hostname of the zone**, also hostnames of other apps and hostnames that sealedstack does not serve. Pick a prefix
that only the app you mean to protect uses, or a limit that is harmless for the others.

`scope: app` adds `http.host in {...}` with the app's hostnames and needs Pro or higher. `paths` is optional there.
On a Free zone `plan` stops with an explanation when a `rate_limit` asks for more than the list above. On other plans, a
value the plan does not allow is refused by Cloudflare during `apply`.

## Several apps

A zone has one rate limiting ruleset. sealedstack puts every app's limit in it. Apps with the same `requests`,
`period` and `block_for` share **one rule**, and therefore one counter: a client's requests to all of them add up.
Different limits make one rule each, which needs a plan with that many rules (`validate` warns).

## Rules you made by hand

Cloudflare allows one ruleset per zone for rate limiting, and OpenTofu replaces the whole list of rules in it.

- While no app declares `rate_limit`, sealedstack does not read or change your rules.
- If the zone already has a rate limiting ruleset made by hand, `apply` cannot create sealedstack's. Note the rules
  you want to keep, delete them in the dashboard, then apply. `sealedstack check` reports this before you apply.
- Rules added by hand to sealedstack's ruleset are removed by the next `apply`; `check` warns about them.

Removing the last `rate_limit` removes the ruleset on the next `apply`.

## Choosing a number

The counter is per IP, so everyone behind one office or mobile carrier NAT shares it. Count the requests one page
load or app start makes on the limited paths (browser developer tools, network tab; `OPTIONS` preflights count too),
allow for several users starting at once, and leave room above that. Counting is approximate: it is per Cloudflare
data centre and can lag by a few seconds, so use it to stop scripts, not as an exact quota. The app should treat a
429 as "retry shortly". Server-to-server callers (webhooks, ingest scripts) on a limited path are counted too.

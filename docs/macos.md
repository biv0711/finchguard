# Optional Mac-wide hostname blocks

This separate step affects **all users and apps** using the macOS system resolver. It can interfere with sign-in, abuse prevention or error reporting. Skip it on managed machines unless your administrator approves. It won't override encrypted DNS, existing connections or cached addresses in every app.

Check for existing entries first. Preserve any rules already on your Mac.

```sh
grep -E 's-cdn.anthropic.com|a-api.anthropic.com|a-cdn.anthropic.com|o1158394.ingest.us.sentry.io' /etc/hosts
```

If none are present, open `sudo nano /etc/hosts` and append this marked block once.

```text
# BEGIN FinchGuard
0.0.0.0 s-cdn.anthropic.com a-api.anthropic.com a-cdn.anthropic.com o1158394.ingest.us.sentry.io
:: s-cdn.anthropic.com a-api.anthropic.com a-cdn.anthropic.com o1158394.ingest.us.sentry.io
# END FinchGuard
```

Save, run `sudo dscacheutil -flushcache` and restart affected apps. Verify without sending anything to the tracking hosts.

```sh
python3 - <<'PY'
import socket
for host in 's-cdn.anthropic.com a-api.anthropic.com a-cdn.anthropic.com o1158394.ingest.us.sentry.io'.split():
    addresses = {r[4][0] for r in socket.getaddrinfo(host,443)}
    print(host, addresses)
    if not addresses or addresses - {'0.0.0.0','::'}:
        raise SystemExit('Unexpected resolver result')
PY
```

Unspecified addresses can route locally on some systems. This checks name resolution only. Run the README's model test separately.

**Rollback** by removing only the lines from BEGIN FinchGuard through END FinchGuard that you added. Flush the resolver cache again and restart affected apps. Removing the launcher alone leaves these manual rules in place.

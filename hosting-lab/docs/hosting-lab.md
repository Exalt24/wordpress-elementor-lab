# Hosting lab

A domain's DNS and HTTPS set up and checked end to end on one machine. Two name servers answer for the invented domain `example.test`, standing in for the provider a domain is leaving and the provider it is moving to; WordPress runs behind Caddy on HTTPS under `www.example.test` and the subdomain `shop.example.test`. Nothing here touches a registrar, a real domain, a real certificate authority or a paid host.

## What is set up

| Part | Setting |
|---|---|
| Name servers | CoreDNS twice, "old" on port 5300 and "new" on port 5301, each loading a zone file for `example.test` |
| Records | A at the apex and for `mail`, NS, `www` as a CNAME to the apex, `shop` as a CNAME to `www`, MX to `mail`, SPF, one DKIM key record and a DMARC policy (the key is invented) |
| Web | WordPress 7 on Apache and MariaDB, installed with WP-CLI, its home and site address set to `https://www.example.test:8443` |
| HTTPS | Caddy 2 with its own local certificate authority, one certificate covering `www` and `shop`, plain HTTP sent to HTTPS |

`scripts/setup.sh` builds all of it from nothing and copies the authority's root certificate out for the checks.

## What the checks do

`scripts/dns_check.py rules` asks one server for the records a working site and mailbox need and refuses a missing or doubled SPF record, an SPF that does not end in `-all` or `~all`, a missing DMARC policy, a DKIM record with no key, an MX target with no address, a `www` or `shop` name that does not lead to an address (a CNAME chain is followed, with a limit so a loop ends) and a CNAME at the apex.

`scripts/dns_check.py compare` asks the old and the new server the same nine questions and names every record that differs. It is the check to run before a domain's name servers are changed: the switch is safe when the new server already answers exactly like the old one, so the change itself moves nothing.

`scripts/tls_check.py` connects to the local address but names each host in the handshake, so Python verifies the chain against Caddy's root certificate and the host name against the certificate. It then checks the days left, that the page answers, that a handshake under a name not on the certificate is refused, and that plain HTTP redirects to HTTPS on the same host.

## Results (own runs, 2026-12-06)

| Run | Result |
|---|---|
| The lab as configured (`docs/hosting_run_correct.txt`) | rules 0 problems, 9 record sets compared 0 problems, 2 of 2 hosts pass |
| The new server loads a zone with the MX record left out, and a host that is not on the certificate is asked for (`docs/hosting_run_planted_defects.txt`) | the rules name "no MX record at example.test", the comparison names `example.test MX` (old answers `10 mail.example.test.`, new answers nothing), and `blog.example.test` fails the handshake: 1 of 2 hosts pass |
| The correct zone loaded again | 9 record sets compared, 0 problems |

`tests/test_hosting_lab.py` runs the rule functions against a fake resolver that serves a zone from a table and a fake certificate, and `tests/mutation_check.py` breaks 26 rules in the two scripts one at a time; every break turns a test red (five survived the first run and tests were added for each).

## Run it

```bash
bash hosting-lab/scripts/setup.sh
python hosting-lab/scripts/dns_check.py rules example.test 127.0.0.1:5300
python hosting-lab/scripts/dns_check.py compare example.test 127.0.0.1:5300 127.0.0.1:5301
python hosting-lab/scripts/tls_check.py hosting-lab/out/caddy-root.crt www.example.test shop.example.test --min-days 0.1
python hosting-lab/tests/test_hosting_lab.py
python hosting-lab/tests/mutation_check.py
```

The DNS check needs `dnspython`; the tests do not. Caddy's local authority issues certificates that last about twelve hours and renews them itself, so the lab runs the check with `--min-days 0.1`; the default floor is seven days. Port 5353 is not used because Windows reserves it for mDNS.

## Limits

The domain is invented and no registrar was used: registering or transferring a domain, a registrar's own DNS panel and a public certificate authority (Let's Encrypt, a host's certificate tool) are not part of this lab. The two name servers are two copies of one program on one machine, so the comparison shows the method and not a provider's behaviour. WordPress is not migrated between hosts here. Only the A, CNAME, MX, NS and TXT record types are checked, with no DNSSEC and no IPv6.

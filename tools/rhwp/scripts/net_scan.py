"""Scan rhwp.exe bytes for network-related indicators (read-only)."""
import re, sys, collections
p = sys.argv[1]
b = open(p, 'rb').read()
pats = {
    'url': rb'https?://[A-Za-z0-9._~:/?#\[\]@!$&\'()*+,;=%-]{4,120}',
    'crates': rb'(reqwest|hyper-[0-9]|hyper::|ureq|curl-sys|isahc|surf::|tokio::net|rustls|native-tls|openssl|tungstenite|h2::)',
    'winapi': rb'(WinHttp[A-Za-z]+|InternetOpen[A-Za-z]*|InternetConnect[A-Za-z]*|URLDownloadToFile[A-Za-z]*|WSAStartup|getaddrinfo|WSASocket[AW]?|connect\x00|ws2_32\.dll|WS2_32\.dll|wininet\.dll|winhttp\.dll)',
    'telemetry': rb'(?i)(telemetry|analytics|sentry|posthog|mixpanel|update[-_ ]check|check[-_ ]for[-_ ]update)',
    'creds': rb'(?i)(\.ssh[/\\]|id_rsa|\.aws[/\\]credentials|\.git-credentials|APPDATA[/\\]|Login Data|\.netrc)',
}
for k, pat in pats.items():
    c = collections.Counter(m.group(0) for m in re.finditer(pat, b))
    print(f'== {k}: {sum(c.values())} hits, {len(c)} distinct')
    for s, n in c.most_common(40):
        print('  ', n, s[:140].decode('latin-1'))

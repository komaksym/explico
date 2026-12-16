# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

| Version | Supported |
| --- | --- |
| `0.2.x` | Yes |
| `< 0.2.0` | No |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report vulnerabilities privately using [GitHub Security Advisories](https://github.com/komaksym/explico/security/advisories/new) for `komaksym/explico`.

Include as much of the following information as possible:

- A clear description of the vulnerability and its potential impact.
- Minimal reproduction steps or a proof-of-concept command/input.
- The `explico` version, Python version, and operating system affected.
- Any suggested mitigation or patch, if known.

We will acknowledge receipt within 5 business days and coordinate a fix and disclosure timeline with you.

## Security Notes

- `explico` runs locally and writes local output files; it does not send repository contents to external LLM APIs.
- Never commit or share `GITHUB_TOKEN` or other credentials in bug reports, logs, or PRs.
- Treat untrusted pull request diffs, board JSON files, and external repository content as untrusted data.

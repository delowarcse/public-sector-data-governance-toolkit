# Security policy

## Supported versions

Security fixes are made for the latest released version.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private vulnerability reporting instead: on the repository page, open the **Security** tab and choose **Report a vulnerability**. You should receive a reply within seven days.

This toolkit handles personal information, so the problems that matter most here are ones that could expose it. For example:

- personal information that survives de-identification when the report says it did not, or a k-anonymity check that passes when it should fail;
- a pseudonym that can be reversed or linked without the key, or a key written somewhere it should not be;
- a scan report, data dictionary or catalogue page that shows the personal information it found instead of masking it;
- a path or SQL injection through a run file, a metadata file or a rules file;
- the web app reachable beyond the computer without the user asking for it;
- any network call made without the user opting in.

If the scanner misses a kind of personal information, that is usually a bug rather than a vulnerability: open an ordinary issue, using made-up values.

## Handling personal data

This project uses only public open data and synthetic data generated in the repository. If you find anything that looks like real personal information, report it privately as above so it can be removed from the history.

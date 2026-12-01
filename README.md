# GBMS Walanwar Digital Certificate Portal

A starter Flask website for issuing Bonafide Certificates, Marks Cards and School Leaving Certificates. Each PDF contains a QR code that opens a public verification page.

## Local setup

1. Install Python 3.10 or later.
2. Create a virtual environment and activate it.
3. Install dependencies: `pip install -r requirements.txt`
4. Set environment variables from `.env.example`. Set a strong `SECRET_KEY` and `ADMIN_PASSWORD`. Do not use the example values in production.
5. Run: `python app.py`
6. Open `http://127.0.0.1:5000`.

The first admin account is created only when the configured `ADMIN_USERNAME` does not already exist and `ADMIN_PASSWORD` is set.

## Deployment requirements

Deploy to a Python hosting service that supports persistent storage. Set the environment variables in the host dashboard. Attach a persistent disk and set `DATABASE_PATH` to a file on that disk. Use HTTPS and a custom school domain or subdomain. The QR code uses the live site's URL when the PDF is generated, so deploy the site before issuing real certificates.

## Important before real student records

- This is a starter implementation, not a deployed or independently security-audited school system.
- Add HTTPS, secure cookie settings, CSRF protection, backups, access logs, rate limiting, and a documented data-retention policy before production use.
- Restrict admin access to authorised staff. Use strong unique credentials and change them if staff roles change.
- Collect only the student information needed for the certificate. Do not publish marks or sensitive personal data on a public verification page unless the school has a lawful basis and approval.
- Marks Cards often contain more fields than this starter form. Extend the data model and PDF layout to include the school's approved marks-card format before using it.
- Have the Head of Institution approve the certificate wording, signature block, seal, and numbering convention.
- Test every QR code after deployment and keep offline backups of the database.

## Included features

- Admin login
- Issue Bonafide, Marks Card and School Leaving Certificate records
- Automatic certificate numbers
- PDF generation with unique QR codes
- Public verification page
- Certificate revocation
- SQLite database

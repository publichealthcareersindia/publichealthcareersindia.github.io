# Trilok | Public Health Careers India
Independent career board for public health and community medicine opportunities in India. No subscriptions or paid APIs are needed.

## Deploy the GitHub Pages version
1. Sign into your own GitHub account and create a **public** repository named `publichealthcareersindia.github.io` with default branch `main`. Public repository data is visible to everyone; never upload credentials or applicant information.
2. Upload all files in this package, including the hidden `.github/workflows/update.yml` directory (use Git or GitHub Desktop). Ignore the Sites-specific `.openai` manifest.
3. Settings → Pages → Build and deployment → Source: GitHub Actions. Enable Actions and allow the workflow its declared contents write permission. Do not grant write access to anyone else.
4. Actions → Refresh public health careers → Run workflow. Verify scan log, changes, artifact, and deployment. URL will be `https://publichealthcareersindia.github.io/`.
5. After verifying the live results and links, add the URL to Instagram bio. GitHub schedules at UTC minute 17 every hour at IST minute 47; schedules may be delayed or disabled after inactivity.

## Owner-only maintenance
Job Management is available separately to the authorized owner through a Google-authenticated private workspace; the public site has no job editor. GitHub's authenticated repository write access remains the publishing security boundary. To add/edit/remove jobs, prepare the complete JSON file privately, then replace `dist/data/jobs.json` in the repository, or edit that file through GitHub's authenticated editor. Never put a token/password in client code.
The workflow scans public configured HTML recruitment tables only where robots.txt allows access; access failure is recorded, no bypass. The scanner automatically publishes eligible source-checked notices in jobs.json or internships.json after matching a distinct relevant title, explicit current deadline, readable official detail, qualification criteria and application instructions. Newly published records are labelled automated official-source checks, not individual eligibility guarantees. Unsupported, blocked, ambiguous, unreadable or incomplete notices stay unverified. Text PDFs are read with Poppler; scanned/image-only PDFs are not OCRed. The owner need not review a queue to run the system; optional manual additions remain supported. Other sources are directory-only pending suitable access/permissions. For new sources, add a verified career page to sources.json, confirm terms/robots and table support before enabling scan. Candidate dedup uses source and record fingerprint; public dedup uses ID and normalized role/organisation/notification. Expired roles move to archive after the IST end date; the page also hides expired dates without waiting on the scanner. Check actual time-of-day deadlines on the notice. Manual review remains optional for leads that fail automatic checks; applicants must verify complete criteria. No claim of nationwide completeness.

## Local testing
Run `python -m unittest discover -s tests`, `node --check dist/app.js`, `node --check dist/internships.js`.
To preview, serve `dist` with `python -m http.server 8000 --directory dist`. Run `python scripts/scan.py` to exercise your permitted live sources, read status.json and review_queue.json. A failed network source must be inspected before claiming operation.
Initial data manually checked against official WB Health and NHSRC notices on 27 Dec 2026; each listing has original document and official portal. No fabricated listings.

## Expanded public health scope
Qualification pathways include MPH, PhD, BDS, BSc Nursing, MBBS, MD Community Medicine, AYUSH and relevant allied public health qualifications. Tags are not proof of standalone eligibility. The public discovery section shows clearly unverified notices; only reviewed jobs go into jobs.json. Configured sources are checked every hour where robots.txt allows. Directory-only and skipped sources require manual review.

## Internships
Open internships.html for the separate India/worldwide programme directory and unverified internship notices. Owner may edit dist/data/internships.json in GitHub. Programme records are not necessarily open positions; new dated calls can be added automatically after conservative checks. Internship scans are attempted at the hourly interval; robots and parsing failures are recorded in dist/data/internship-status.json.

Permanent/regular roles and PhD admissions are separate opportunity types. Expired jobs and dated internship calls remain searchable, with application links suppressed for expired calls. The hourly schedule is a target; GitHub and external sources may delay or fail.

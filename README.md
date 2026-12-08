# Portfolio Website

Adam Ray Alcala's consulting portfolio, presenting web application development, API integration, cloud automation, and internal tools.

## Local preview

No build step or package installation is required. From this repository, run:

```sh
python -m http.server 4173 --bind 127.0.0.1
```

Open http://127.0.0.1:4173. You can also open `index.html` directly. Google Fonts is optional; the page falls back to system fonts when it is unavailable.

## Content and contact

Edit the services and project descriptions in `index.html`, visual styles in `style.css`, and the email draft behavior in `script.js`.

After editing CSS or JavaScript, run `python .github/scripts/version-assets.py` and commit the generated files in `assets/` together with `index.html`. Filenames include a content hash so browsers and CloudFront do not combine a new page with cached old code. Keep prior versioned assets while cached pages might still reference them. The original `style.css` and `script.js` remain available for older page versions.

The inquiry form opens the visitor's email app. It does not send email, save submissions, or require AWS credentials. Visitors can also use the direct email link. If a backend or form service is added later, update the form's explanation to reflect its actual behavior.

Project descriptions are based on the original portfolio. The workflow illustration is conceptual, not a screenshot of an internal IBM application. Add named testimonials, public project links, or measured outcomes only once their wording and permission to publish have been confirmed.

## Verification

```sh
node --check script.js
python .github/scripts/version-assets.py --check
git diff --check
```

Check navigation, expandable project details, inquiry validation, and service selection in a browser. Verify the desktop layout and widths of 320px, 390px, and 768px. Keyboard users can skip to content; reduced-motion preferences disable smooth scrolling.

## Publishing

Changes on a feature branch are local previews until pushed and merged into `source`. A push to `source` triggers the existing S3 deployment workflow. The redesign uses the same static HTML/CSS/JavaScript structure; no hosting migration is required.

PRs run asset-version and JavaScript syntax checks. Deployment repeats these checks, serializes production runs, uploads assets first, and publishes the entry page last with a browser revalidation header. Existing CloudFront cache policies may impose their own minimum TTL; an immediate global HTML refresh requires invalidating `/` and `/index.html` on the distribution. No distribution permissions or cache policies are changed by this repository.

To roll back, revert the relevant squash commit through a PR into `source`; the deployment workflow republishes the previous page and asset references.

## Tech Stack

* HTML
* CSS
* JavaScript

## Hosting

* AWS S3 (Static Website Hosting)

## Automated Deployment Pipeline

This repository uses GitHub Actions to automatically deploy the portfolio website to an AWS S3 static website bucket on every push to the `source` branch.

![GitHub Actions to AWS S3 Deployment Pipeline](html_finalprojimages/automated_deployment_pipeline_diagram.png)

## Author

Author:         Adam Ray Alcala


Date Created:   12/06/2025


Last Modified:  01/09/2026


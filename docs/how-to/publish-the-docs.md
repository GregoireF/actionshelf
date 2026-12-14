# Publish the documentation site

The site at <https://gregoiref.github.io/actionshelf/> is built by Zensical from `docs/` and deployed by `.github/workflows/pages.yml`. The workflow runs on every push to `main` that changes the documentation, the code (the API reference comes from the docstrings) or the lockfile. The site documents all the actionshelf repositories, and the catalog and the action link to it.

GitHub Pages uses the GitHub Actions source: `actions/upload-pages-artifact` uploads the site and `actions/deploy-pages` deploys it to the `github-pages` environment, with HTTPS enforced. Pages is turned on once per repository.

## Turn Pages on

Do this once, after the repository exists:

```console
$ gh api -X POST repos/GregoireF/actionshelf/pages -f build_type=workflow
$ gh api repos/GregoireF/actionshelf/pages --jq '{build_type, html_url, https_enforced}'
{"build_type":"workflow","html_url":"https://gregoiref.github.io/actionshelf/","https_enforced":true}
```

You can also do it in the repository settings, under Pages, by choosing GitHub Actions as the source.

## Deploy

Push to `main`, or start the workflow by hand:

```console
$ gh workflow run pages.yml -R GregoireF/actionshelf
```

## Build the site locally

```console
$ uv run --group docs zensical build --strict    # writes site/
$ uv run --group docs zensical serve             # serves it on http://localhost:8000
```

`--strict` fails on a broken link, a missing page or a docstring that mkdocstrings cannot read, exactly as the deployment does.

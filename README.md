# platform

Delivery platform for practicum team projects in the LABSE lab (ADR 0014 in `tekkomundip/iac`).

A team pushes to its own repo. GitHub Actions builds an image. Argo CD deploys it to
`https://<env>.labse.ce.undip.ac.id/<name>/` on dev, stg and prod. Promotion to stg and prod is a reviewed pull request.

## What lives here
- `projects/<name>.yaml`: the registry. One file per team project. Onboarding a team = a PR that adds a file.
- `charts/app/`: the Helm chart every project is deployed with. Teams only provide values (`deploy/*.yaml` in their repo).
- `argocd/`: the Argo CD `AppProject` and `ApplicationSet` that turn the registry into one Argo CD application per project per environment.
- `scripts/validate.py`: registry checks, run by CI on every PR.

## Registry entry
```yaml
name: hello            # URL path and identity. a-z0-9-, 3-30 chars, starts with a letter. Immutable.
year: 2026             # academic year the project starts. Internal names only, not in the URL.
repo: tekkomundip/2026-hello
team: lab-sample       # free text: team or class group
```
Derived, never typed by hand:
- URL: `https://<env>.labse.ce.undip.ac.id/hello/`
- Kubernetes namespace: `p2026-hello`
- PostgreSQL database and role: `p2026_hello`
- Image: `ghcr.io/tekkomundip/2026-hello:<git sha>`

To archive a project, move its file to `projects/archived/`. Argo CD removes the apps; the database is kept.

## Where Argo CD reads each environment
- dev: branch `env/dev` of the team repo. CI force-pushes it on every merge to `main` (main + one commit setting the new tag),
  so `main` can be fully protected and the CI bot never needs to bypass review.
- stg, prod: branch `main`. `deploy/stg.yaml` and `deploy/prod.yaml` change only through promotion or rollback PRs.

## Onboarding a team
One pull request (ADR 0019, ADR 0020 in `tekkomundip/iac`):
1. A lecturer or TA opens a PR here adding `projects/<name>.yaml` (copy `projects/hello.yaml`; `team` is the GitHub team
   slug, for example `2026-<name>`). CI validates it; every error says how to fix it. Merge.
   `main` accepts changes only through a PR with a green `validate` check.
2. Within a minute, workflow `reconcile` (GitHub App `labse-lab`) creates the team `team` if missing, the repo
   `tekkomundip/<year>-<name>` from `tekkomundip/template-app`, gives the team write access and adds the ruleset.
   The lecturer or TA adds the students to the team: `https://github.com/orgs/tekkomundip/teams/<team>`.
3. Argo CD creates the namespace; an agent on each lab VM creates the database and the `database` secret.
   The first merge to `main` in the team repo goes live on dev. stg and prod stay 404 until the first promotion.

`reconcile` also runs daily: a removed ruleset, an edited CI/CD stub or a student with admin rights is put back.
Run it by hand from Actions (option `dry_run` shows what it would change).

## Team CI/CD (ADR 0020)
Team repos hold three stubs (`ci.yml`, `promote.yml`, `rollback.yml`) that call the workflows here:
- `.github/workflows/team-ci.yml`: tests (`docker build --target test`), manifests, image, gate on PRs, deploy to dev.
- `.github/workflows/team-deploy.yml`: promotion and rollback PRs, with the gate.
- `.github/actions/gate/`: the promotion rules, reported as commit status `gate`.

Teams call `@v1`. A compatible fix moves tag `v1`; a breaking change ships as `v2` with a migration note.

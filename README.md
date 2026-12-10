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
1. The team creates its repo from the template `tekkomundip/2026-hello` (or GitHub Classroom with that template). Repo name: `<year>-<name>`.
2. A lecturer or TA opens a PR here adding `projects/<name>.yaml`. CI validates it; every error says how to fix it. Merge.
   `main` accepts changes only through a PR with a green `validate` check.
3. Nothing else (ADR 0019 in `tekkomundip/iac`): Argo CD creates the namespace, an agent on each lab VM creates the
   database and the `database` secret within a few minutes. The first push to `main` in the team repo goes live on dev.

## Team CI/CD (ADR 0020)
Team repos hold three stubs (`ci.yml`, `promote.yml`, `rollback.yml`) that call the workflows here:
- `.github/workflows/team-ci.yml`: tests (`docker build --target test`), manifests, image, gate on PRs, deploy to dev.
- `.github/workflows/team-deploy.yml`: promotion and rollback PRs, with the gate.
- `.github/actions/gate/`: the promotion rules, reported as commit status `gate`.

Teams call `@v1`. A compatible fix moves tag `v1`; a breaking change ships as `v2` with a migration note.

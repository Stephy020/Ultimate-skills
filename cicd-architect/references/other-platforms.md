# Non-GitHub CI platforms

Working skeletons for the platforms this skill supports when the repo does not live on GitHub. Same principles apply everywhere: least privilege, pinned versions, cached dependencies, fast feedback first, no secrets in config.

## Contents

- [GitLab CI](#gitlab-ci)
- [CircleCI](#circleci)
- [Azure Pipelines](#azure-pipelines)
- [Bitbucket Pipelines](#bitbucket-pipelines)
- [Jenkins](#jenkins)
- [Concept mapping](#concept-mapping)

## GitLab CI

`.gitlab-ci.yml`:

```yaml
stages: [quality, test, build, deploy]

default:
  image: node:22-alpine
  interruptible: true
  cache:
    key:
      files: [pnpm-lock.yaml]
    paths: [.pnpm-store]
  before_script:
    - corepack enable && pnpm config set store-dir .pnpm-store
    - pnpm install --frozen-lockfile

variables:
  FF_USE_FASTZIP: "true"

lint:
  stage: quality
  script: [pnpm run lint, pnpm exec tsc --noEmit]

test:
  stage: test
  services:
    - name: postgres:16-alpine
      alias: postgres
    - name: redis:7-alpine
      alias: redis
  variables:
    POSTGRES_PASSWORD: postgres
    DATABASE_URL: postgres://postgres:postgres@postgres:5432/app_test
  script: [pnpm test --coverage]
  coverage: '/Statements\s*:\s*(\d+\.\d+)%/'
  artifacts:
    when: always
    reports:
      junit: junit.xml
    expire_in: 1 week

container:
  stage: build
  image: docker:27
  services: [docker:27-dind]
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  script:
    - echo "$CI_REGISTRY_PASSWORD" | docker login -u "$CI_REGISTRY_USER" --password-stdin "$CI_REGISTRY"
    - docker build -t "$CI_REGISTRY_IMAGE:$CI_COMMIT_SHA" .
    - docker push "$CI_REGISTRY_IMAGE:$CI_COMMIT_SHA"

deploy:prod:
  stage: deploy
  environment:
    name: production
    url: https://example.com
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
      when: manual            # approval gate
  script: [./scripts/deploy.sh]
```

Notes: use `rules:` (not the deprecated `only/except`); mark secrets as protected + masked CI/CD variables; GitLab ships SAST/secret detection/dependency scanning templates via `include: template: Security/*.gitlab-ci.yml`; `interruptible: true` plus auto-cancel redundant pipelines saves minutes; use `needs:` for a DAG instead of strict stage ordering.

## CircleCI

`.circleci/config.yml`:

```yaml
version: 2.1

orbs:
  node: circleci/node@6.3.0          # pin orb versions

jobs:
  test:
    docker:
      - image: cimg/node:22.11
      - image: cimg/postgres:16.4
        environment:
          POSTGRES_USER: postgres
          POSTGRES_DB: app_test
    resource_class: medium
    steps:
      - checkout
      - node/install-packages: { pkg-manager: pnpm }
      - run: pnpm run lint
      - run:
          name: Test
          command: pnpm test --reporter=junit --outputFile=./reports/junit.xml
      - store_test_results: { path: ./reports }
      - store_artifacts: { path: ./coverage }

workflows:
  ci:
    jobs:
      - test
      - deploy:
          requires: [test]
          context: production-secrets      # contexts hold secrets
          filters:
            branches: { only: main }
```

Notes: contexts are the secret boundary - restrict them to specific groups; use `cimg/*` convenience images; caching is explicit (`save_cache`/`restore_cache`) unless an orb handles it.

## Azure Pipelines

`azure-pipelines.yml`:

```yaml
trigger:
  branches: { include: [main] }
pr:
  branches: { include: [main] }

pool:
  vmImage: ubuntu-latest

variables:
  NODE_VERSION: "22.x"

stages:
  - stage: CI
    jobs:
      - job: test
        timeoutInMinutes: 20
        steps:
          - task: NodeTool@0
            inputs: { versionSpec: $(NODE_VERSION) }
          - task: Cache@2
            inputs:
              key: 'npm | "$(Agent.OS)" | package-lock.json'
              path: $(npm_config_cache)
          - script: npm ci
          - script: npm run lint && npm test
          - task: PublishTestResults@2
            condition: succeededOrFailed()
            inputs: { testResultsFiles: "**/junit.xml" }

  - stage: Deploy
    dependsOn: CI
    condition: and(succeeded(), eq(variables['Build.SourceBranch'], 'refs/heads/main'))
    jobs:
      - deployment: prod
        environment: production        # approvals configured on the environment
        strategy:
          runOnce:
            deploy:
              steps: [ { script: ./scripts/deploy.sh } ]
```

Notes: use variable groups backed by Key Vault for secrets; `deployment` jobs (not `job`) get environment approvals and deployment history; service connections with workload identity federation replace stored cloud keys.

## Bitbucket Pipelines

`bitbucket-pipelines.yml`:

```yaml
image: node:22

definitions:
  caches:
    pnpm: $HOME/.pnpm-store
  services:
    postgres:
      image: postgres:16
      variables: { POSTGRES_PASSWORD: postgres, POSTGRES_DB: app_test }

pipelines:
  pull-requests:
    "**":
      - step:
          name: Quality
          caches: [pnpm]
          script:
            - corepack enable && pnpm install --frozen-lockfile
            - pnpm run lint && pnpm exec tsc --noEmit
      - step:
          name: Test
          services: [postgres]
          script: [pnpm test]
  branches:
    main:
      - step: { name: Build, script: [pnpm run build], artifacts: [dist/**] }
      - step:
          name: Deploy
          deployment: production      # deployment environments hold secured variables
          trigger: manual
          script: [./scripts/deploy.sh]
```

Notes: secured repository variables are masked; `deployment:` names map to Bitbucket deployment environments with their own restricted variables; step minutes are billed per build minute so keep steps parallel and small.

## Jenkins

`Jenkinsfile` (declarative):

```groovy
pipeline {
  agent { docker { image 'node:22-alpine' args '-u root' } }
  options {
    timeout(time: 30, unit: 'MINUTES')
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '30'))
  }
  environment { CI = 'true' }
  stages {
    stage('Install') { steps { sh 'corepack enable && pnpm install --frozen-lockfile' } }
    stage('Quality') {
      parallel {
        stage('Lint')      { steps { sh 'pnpm run lint' } }
        stage('Typecheck') { steps { sh 'pnpm exec tsc --noEmit' } }
      }
    }
    stage('Test') {
      steps { sh 'pnpm test' }
      post { always { junit 'junit.xml' } }
    }
    stage('Deploy') {
      when { branch 'main' }
      steps {
        withCredentials([string(credentialsId: 'deploy-token', variable: 'TOKEN')]) {
          sh './scripts/deploy.sh'
        }
      }
    }
  }
  post { failure { echo 'notify the team' } }
}
```

Notes: never interpolate credentials with Groovy `"${TOKEN}"` inside `sh` (it lands in the build log and process list) - use single quotes so the shell expands it; keep plugins minimal and updated; use ephemeral agents; store the Jenkinsfile in the repo so pipeline changes are reviewed.

## Concept mapping

| Concept | GitHub Actions | GitLab CI | CircleCI | Azure Pipelines | Jenkins |
|---|---|---|---|---|---|
| Unit of work | job | job | job | job | stage |
| Ordering | `needs` | `stages` / `needs` | `requires` | `dependsOn` | stage order / `parallel` |
| Condition | `if:` | `rules:` | `filters` | `condition` | `when` |
| Matrix | `strategy.matrix` | `parallel: matrix` | `matrix` | `strategy.matrix` | `matrix` |
| Secrets | secrets / environments | masked CI variables | contexts | variable groups / Key Vault | credentials |
| Cache | `actions/cache` | `cache:` | `save_cache` | `Cache@2` | plugin/workspace |
| Artifacts | `upload-artifact` | `artifacts:` | `store_artifacts` | `PublishBuildArtifacts` | `archiveArtifacts` |
| Services | `services:` | `services:` | extra docker images | container jobs | sidecar containers |
| Reuse | reusable workflows / composite | `include`/`extends` | orbs | templates | shared libraries |
| Approval | environments | `when: manual` | approval job | environment checks | `input` step |
| Cloud auth | OIDC | OIDC (`id_tokens`) | OIDC | workload identity federation | plugin/OIDC |

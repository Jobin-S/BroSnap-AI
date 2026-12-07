<div align="center">

# BroSnap

**AI-powered event photo organisation. Built for privacy, productivity and human control.**

Group photos by person, review AI-generated results and export organised collections — with image processing on your own computer.

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%20x64-0078D4)](docs/WINDOWS_PACKAGING.md)
![Processing: Local-first](https://img.shields.io/badge/Processing-Local--first-238636)
![Status: Early-stage](https://img.shields.io/badge/Status-Early--stage-orange)
[![License: MIT (source code)](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Overview](#overview) · [Impact](#real-world-impact) · [Architecture](#architecture) · [Getting started](#getting-started) · [Contributing](#contributing)

</div>

## Overview

BroSnap is a local-first desktop application that helps event photographers, media teams, educational institutions and organisations organise large collections of photographs by person.

Instead of manually inspecting each image and repeatedly identifying the same individuals, operators can use computer vision to generate suggested groups, review and correct them, and export the original photographs into person-specific folders.

The project focuses on making existing AI techniques useful in a real operational workflow. It combines face detection, facial embeddings, identity clustering, persistent references and human review in one desktop application. Original images remain untouched; exports create copies.

BroSnap was developed by [Jobin Selvanose](https://github.com/Jobin-S) and has been used internally at Brototype for event photograph organisation. It is currently an early-stage project, with source code available for inspection and further development.

## Real-world impact

### Internal case study — Brototype

In an initial internal event-photo organisation workflow, two employees previously spent approximately 12 hours each manually categorising photographs. With BroSnap, one employee completed an equivalent workload in approximately 6–7 hours.

| Metric | Manual workflow | With BroSnap | Improvement |
| :--- | ---: | ---: | ---: |
| Employees required | 2 | 1 | 50% fewer |
| Elapsed completion time | 12 hours | 6–7 hours | ~46% less |
| Total human effort | 24 person-hours | 6–7 person-hours | ~73% less |
| Person-hours saved | — | 17–18 hours | Per equivalent workload |
| Labour productivity | 1× | ~3.7× | At the midpoint of the reported range |

> **Approximately 73% less human effort** in the initial reported internal workflow.

These figures are based on the project's reported internal use at one event, not an independently audited benchmark. Percentage and productivity estimates use 6.5 hours as the midpoint of the reported range, and assume comparable workloads and that both employees previously worked 12 hours each. Actual results depend on image volume, hardware, photo quality and the amount of manual review required. No general recognition accuracy or performance guarantee is claimed.

## Features

- **Local AI processing:** detect faces and generate facial representations on the device rather than sending photographs to a cloud inference API.
- **Automatic grouping:** suggest collections of photographs containing the same individual using facial similarity and clustering.
- **Human-in-the-loop review:** inspect and correct suggested identities instead of relying on fully automated decisions.
- **Known-person references:** retain local identity references to assist subsequent organisation tasks.
- **Person-based export:** copy original images into organised folders for downstream use.
- **Non-destructive workflow:** preserve source images in their existing locations.
- **Desktop application:** React-based interface with a packaged Python processing backend and a Tauri shell.

## How it works

```mermaid
flowchart TD
    A[Select event photographs] --> B[Local face detection]
    B --> C[Generate facial embeddings]
    C --> D[Group similar faces]
    E[Known-person references] --> D
    D --> F[Operator review and corrections]
    F --> G[Export copies by person]
    F --> H[(Local identity data)]
    H --> E
```

1. Select a collection of event photographs.
2. Detect faces and compute embeddings using the local AI backend.
3. Group similar facial representations into suggested identities.
4. Review groups and correct errors or assign names where appropriate.
5. Export copies of the original images into person-specific folders.

BroSnap does not guarantee that every detected face will be correctly grouped. Operator verification is an essential part of the workflow.

## Architecture

BroSnap separates the operator interface, desktop lifecycle management and AI processing into distinct components.

```mermaid
flowchart LR
    subgraph Device[Local computer]
        UI[React / TypeScript interface] --> Shell[Tauri v2 desktop shell]
        Shell --> API[FastAPI Python sidecar]
        UI -->|Local API| API
        API --> AI[InsightFace / ONNX inference]
        AI --> CL[Face clustering]
        API --> DB[(SQLite)]
        API --> FS[Local source photos and exports]
    end
    Model[External model source] -. Initial model download .-> AI
```

| Layer | Technology | Responsibility |
| :--- | :--- | :--- |
| User interface | React, TypeScript, Vite | Import, inspect, review and export workflows |
| Desktop shell | Tauri v2 | Desktop integration and backend lifecycle |
| API | Python, FastAPI | Local orchestration and processing endpoints |
| Computer vision | InsightFace, ONNX | Face detection and embedding generation |
| Grouping | DBSCAN | Density-based clustering of similar facial representations |
| Persistence | SQLAlchemy, SQLite | Local project and identity data |
| Distribution | PyInstaller, NSIS | Python sidecar packaging and Windows installer |

### Design decisions

- **Local-first inference:** photographs and facial representations do not need to be sent to a cloud processing service.
- **Process isolation:** the desktop application runs its AI backend as a separate process. The packaged backend uses a dynamically selected loopback port and a per-launch token.
- **Human verification:** suggested groups remain subject to review and correction.
- **Non-destructive storage:** source images are referenced in place and exports create copies rather than modifying originals.
- **Local persistence:** project data and identity references remain on the user's device.

Initial model acquisition may require internet access; local processing is distinct from a completely offline installation experience.

## Getting started

### Windows desktop application

Windows 10/11 x64 is the documented desktop packaging target. Check [GitHub Releases](https://github.com/Jobin-S/BroSnap-AI/releases) for available builds. If an installer has not been published, follow the build instructions below.

When using a packaged build:

1. Install the Windows setup executable from a trusted source and verify its checksum.
2. Launch BroSnap. If the required model is not present, the current application may attempt to download it.
3. Select an authorised collection of event photographs and start processing.
4. Review the suggested groups and export the organised images.

**Important:** review the [model licensing terms](#third-party-components-and-ai-models) before starting the application or downloading model weights. Current installers may be unsigned and trigger Windows SmartScreen warnings. Do not bypass security warnings for untrusted builds.

### Run from source on Windows

Prerequisites: Git, Python 3.12 and Node.js 20 or later. The Rust toolchain is also required when working on the desktop shell or building the installer.

```powershell
git clone https://github.com/Jobin-S/BroSnap-AI.git
cd BroSnap-AI
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev,insightface]"
cd frontend
npm install
cd ..
.\scripts\dev.ps1
```

The development script launches the local API and frontend. The backend uses port `8765` during development; the Vite frontend proxies API requests to it.

### Run in development mode on macOS or Linux

The repository documents a browser-based development workflow for macOS and Linux. This is not a claim of native desktop installer support on those platforms.

```bash
git clone https://github.com/Jobin-S/BroSnap-AI.git
cd BroSnap-AI
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev,insightface]'
cd frontend && npm install && cd ..
.venv/bin/uvicorn brosnap.api:app --app-dir backend --host 127.0.0.1 --port 8765 --reload
```

In a second terminal, from the repository root:

```bash
cd frontend
npm run dev
```

See the [developer setup guide](docs/DEV_SETUP.md) for model setup and additional information. Installation of native dependencies can vary by operating system.

### AI model setup

The current implementation expects the InsightFace `buffalo_l` model pack. A locally available pack can be placed under `models/buffalo_l/` during development; otherwise the backend may attempt to retrieve the pack from InsightFace's official release.

The model weights are not included in this repository or the packaged installer. The application's source code licence does not grant rights to use those weights. Verify that your intended use is permitted before installation, download or processing. See the [third-party model licensing notice](#third-party-components-and-ai-models).

## Build the Windows installer

Use a Windows x64 build machine with Python 3.12 x64, Node.js 20+, Rust stable with the MSVC target, Visual Studio 2022 C++ Build Tools and the Windows SDK.

From the repository root:

```powershell
.\scripts\build_release.ps1
```

The release pipeline produces an NSIS installer and a SHA-256 checksum:

```text
release/<version>/BroSnap_<version>_x64-setup.exe
release/<version>/BroSnap_<version>_x64-setup.exe.sha256
```

Consult the [Windows packaging guide](docs/WINDOWS_PACKAGING.md) and [release process](docs/RELEASE.md) for CI builds, clean-machine validation and update procedures. Code signing and wider release validation remain important before broad distribution.

## Repository structure

```text
BroSnap-AI/
├── .github/workflows/   # Build automation
├── backend/             # Local Python API and AI processing
├── desktop/             # Tauri desktop integration
├── docs/                # Developer and release documentation
├── frontend/            # React and TypeScript interface
├── resources/           # Application resources
├── scripts/             # Development and packaging scripts
├── tests/               # Automated tests
├── VERSION              # Application version
└── pyproject.toml       # Python project configuration
```

### Testing and verification

On Windows, after completing development setup:

```powershell
.\.venv\Scripts\python -m pytest
cd frontend
npm run build
cd ..
.\scripts\check_repo_clean.ps1
```

The repository excludes generated builds, model weights, logs, user projects and local databases. Please do not commit real event photographs or facial representations.

## Privacy and responsible use

BroSnap is designed for authorised event-photo organisation, not covert identification, surveillance or consequential identity decisions.

- Only process images that you have appropriate permission and a lawful basis to use. Obtain consent where required.
- Treat facial embeddings, crops, names, databases and exported collections as sensitive personal information. Local processing alone does not eliminate privacy risks.
- Restrict access to the computer and its stored data; apply appropriate retention, backup and deletion policies.
- Review suggested identity groups before distributing photographs. Recognition quality can vary with lighting, pose, image quality and other factors.
- Do not share real photographs, embeddings, personal identifiers or unredacted logs in public issues or pull requests.

Installed runtime data is stored under `%LOCALAPPDATA%\BroSnap`, including project data, identity references, model files, logs and backups. Uninstallation may preserve runtime data; users should manage removal separately when required.

## Project status and roadmap

BroSnap has been used for an initial internal event workflow. It has not yet undergone broad public adoption or independent evaluation.

Potential next steps:

- [ ] Document reproducible processing-time and grouping-quality benchmarks.
- [ ] Publish a demonstration using authorised or synthetic example photographs.
- [ ] Clarify model permissions for operational deployment and evaluate suitably licensed alternatives.
- [ ] Improve installer signing and clean-machine release validation.
- [ ] Improve operator workflows based on feedback from real users.
- [ ] Evaluate additional platforms and hardware configurations.

These are proposed directions, not promises of currently available functionality.

## Documentation

| Guide | Description |
| :--- | :--- |
| [Developer setup](docs/DEV_SETUP.md) | Local development and model configuration |
| [Windows packaging](docs/WINDOWS_PACKAGING.md) | Desktop build and installation details |
| [Release process](docs/RELEASE.md) | Versioning, checksums and release validation |

## Contributing

Feedback, bug reports and contributions are welcome.

1. Open an [issue](https://github.com/Jobin-S/BroSnap-AI/issues) to discuss a bug or proposed improvement.
2. Fork the repository and create a feature branch.
3. Keep the change focused and add appropriate tests.
4. Run the verification commands and submit a pull request explaining the change.

For performance reports, include your operating system, hardware, application version and reproducible steps. Use synthetic or authorised, non-sensitive sample data.

For security or privacy vulnerabilities, use a private reporting channel if available; otherwise contact the maintainer before publishing sensitive details.

## License

BroSnap's original application source code is licensed under the [MIT License](LICENSE).

Copyright (c) 2026 Jobin Selvanose.

### Third-party components and AI models

Third-party libraries and model weights remain subject to their own licensing terms. The MIT licence for BroSnap's original code does not grant additional rights over these components.

InsightFace's software code is MIT-licensed, but its provided pretrained models, including `buffalo_l`, are limited to non-commercial research under the published model policy unless separate rights have been obtained. Both automatic and manual downloads are subject to this policy. Internal business use should not be assumed to qualify as non-commercial research.

Before any operational or commercial use, obtain appropriate permission or use a model with suitable licensing. For `buffalo_l` licensing enquiries, InsightFace lists `recognition-oss-pack@insightface.ai`.

See the [InsightFace licensing information](https://github.com/deepinsight/insightface#license). BroSnap is not affiliated with or endorsed by the third-party projects it uses.

## Author

**Jobin Selvanose** — Software engineer, product builder and technical educator based in Kerala, India.

[GitHub](https://github.com/Jobin-S)

---

<div align="center">

**Built to reduce repetitive work and give people more control over their tools and data.**

If BroSnap is useful to you, consider starring the repository or contributing feedback.

</div>

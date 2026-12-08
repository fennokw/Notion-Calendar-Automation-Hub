# Canvas Course Exporter

Independent, read-only companion to the existing Canvas-to-Notion automation. It does not change Notion or Canvas. It creates a fresh ZIP snapshot of one selected class each time; existing exports are not overwritten.

## Local usage (works even while this repository is public)

1. Clone or update this repository on your Mac, then open Terminal in its folder.
2. Run `python3 -m venv .canvas-venv && source .canvas-venv/bin/activate`.
3. Run `python -m pip install requests`.
4. Run `python export_canvas_course.py`.
5. If CANVAS_TOKEN is not set in the environment, enter your existing Canvas API token into the hidden terminal prompt. It is not saved by the exporter.
6. Choose the class by number. The archive appears in Downloads/Canvas Course Exports.

Other commands:
- `python export_canvas_course.py --list`
- `python export_canvas_course.py --course 12345`
- `python export_canvas_course.py --course "16.001"`
- `python export_canvas_course.py --course 12345 --output ~/Documents/PrivateCanvas`

## GitHub Actions (reuse existing CANVAS_TOKEN secret; PRIVATE repository only)

This repository was public when the exporter was added. Do not export course material into public artifacts or logs. The workflow deliberately stops before accessing the token or listing courses if the repository is public. The owner can choose to make it private in Settings > General > Danger Zone > Change repository visibility; this is not performed by the exporter and may affect repository sharing. Alternatively use local mode or a separate private repository with the token configured.

After the repository is private:
1. Open Actions > Canvas Course Export > Run workflow.
2. Choose list to see enrolled classes and IDs in the private job log.
3. Run again with export and the course ID (or unique name/code).
4. Download the canvas-course-export artifact from the completed run. Unzip the outer GitHub artifact and then the course ZIP. Artifacts expire after three days.
5. Keep the archive private. Before making a private repo public again, delete prior export runs and artifacts; visibility changes do not guarantee historical artifacts/logs remain private.

## Contents

- Original downloadable course files (PDFs, images, slide decks, code, etc.), deduplicated by Canvas file ID.
- Markdown and original HTML-as-text for course syllabus, pages, assignments, quiz descriptions and announcements.
- COURSE_INDEX.md: module order, resource paths, Canvas source URLs, known gaps.
- MANIFEST.json: structured resource metadata, file hashes, folder mappings, module membership, failures and external links.
- TUTOR_INSTRUCTIONS.md: grounding and practice-problem instructions for your course tutor.

Extract the inner ZIP and upload relevant originals and the index to a ChatGPT Project, or copy them into a private Google Drive folder and use the connected Drive plugin. For large courses, use the index to select relevant files; this exporter does not itself implement PDF OCR, vector search, Drive upload or incremental synchronization.

## Coverage and privacy

Student access only. No submissions, gradebook, quiz answer banks or restricted content. Quiz descriptions are not equivalent to full question banks. Third-party tools, lecture recordings and external websites are recorded as links when discoverable, not downloaded. Files that fail to download are reported; Canvas may silently omit material that your account cannot access. Review the index before treating a snapshot as complete.

Never commit archives, extracted course materials or API tokens. The default local destination is outside the repo. Do not use the --output option to place private content inside a public repository. Follow your institution's policies for course resources and permitted AI use.

## Tests

Run `python -m unittest discover -s tests -p test_canvas_course_export.py -v`. Tests use mock Canvas responses and no live secrets. The GitHub workflow runs the same tests on relevant pushes.

## Link-only attachments

The exporter resolves PDF and other download links embedded in student-visible assignments, pages, announcements and syllabus content, including Canvas's link-only visibility setting. It retains server-supplied link verifiers only for the local download request, never in the manifest or logs. Original HTML may contain private links; keep exports private. It refuses explicitly locked files and reports server authorization failures instead of attempting to circumvent them. The source index and manifest enumerate referenced files, downloaded/missing status and source pages. A successful archive can still contain missing files; check the coverage warning. The general Files listing may be forbidden while these linked files remain accessible.

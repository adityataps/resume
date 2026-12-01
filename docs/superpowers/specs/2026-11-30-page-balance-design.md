# Resume page balance and projects

Update the summary to 6+ years; keep professional experience concise and entirely on
page one. Move a four-row technical-skills selection below experience to use the blank
space. Increase role spacing from 6 to 9 pt and bullet spacing from 3 to 4 pt without
changing body font size. Reserve a 1.3-inch top margin (previously 1.1 inches) to clear
the 0.9-inch QR at 0.35 inches from the page top, including on continuation pages.

Research must remain at the top of page two and Projects at its bottom, as explicitly
requested. Keep Education and Certifications between them. Remove the in-progress
Deep Learning certification from both profiles.

The user selected recent AI/platform projects. Use HomeLab, Clanker Gauntlet, and local
LLM benchmarking in the default profile. Ground claims in the existing code and vault
notes; link only the two public repositories. The benchmark repository is private.
Keep older projects available in the full profile and add the benchmark there too.

Alternatives considered: restore longer experience bullets, expand spacing alone, or
move skills to page one. Use the third approach with modest extra spacing because it
balances the page while making relevant skills easy to find. Moving projects to the
top of page two was rejected by the user.

Repeat the existing bordered QR in the first and default Word headers, maintaining
the image's quiet zone and geometry. Preserve a single authoring placeholder in the
first-page header; the renderer copies it with a header-local image relationship and
a unique drawing ID. No new profile option is needed.

Verify both profiles, every rendered page, source text coverage, experience/skills
on page one, Research/Projects order on page two, and the bordered QR on every page.

Rendering identified a continuation-line overlap in the expanded profile with the
original top margin. A controlled long-paragraph integration test reproduces it;
the extra 0.2-inch header clearance addresses the cause in both profiles.

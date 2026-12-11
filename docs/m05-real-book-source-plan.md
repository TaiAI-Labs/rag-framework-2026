# M05 real-book source selection plan — proposed, not accepted

Issue #9; candidate code 371eef1. No model predictions or review labels generated.

The following six fixed page revisions are proposed for a Vietnamese prose pilot. The owner must verify the actual edition, transcription quality, copyright and applicable attribution/share-alike terms in the intended jurisdiction. Wikisource notices are evidence to inspect, not an independent rights determination. Two fiction works are by the same author, so this is only a minimum two-genre pilot, not representative of all Vietnamese books. No claim of long-book quality or broad genre generalization.

| Work | Genre | Chapter | Permanent source |
|---|---|---|---|
| Việt Nam sử lược — Trần Trọng Kim | history | Quyển I, phần I, chương I | https://vi.wikisource.org/w/index.php?oldid=100834 |
| Việt Nam sử lược — Trần Trọng Kim | history | Quyển I, phần II, chương V | https://vi.wikisource.org/w/index.php?oldid=100842 |
| Cha con nghĩa nặng — Hồ Biểu Chánh | fiction | I | https://vi.wikisource.org/w/index.php?oldid=9161 |
| Cha con nghĩa nặng — Hồ Biểu Chánh | fiction | II | https://vi.wikisource.org/w/index.php?oldid=9162 |
| Người thất chí — Hồ Biểu Chánh | fiction | I | https://vi.wikisource.org/w/index.php?oldid=13610 |
| Người thất chí — Hồ Biểu Chánh | fiction | II | https://vi.wikisource.org/w/index.php?oldid=13611 |

Before showing model predictions, the owner selects a coherent contiguous passage from each chapter, records exact source boundaries and edition information, and confirms all six fit the existing frozen protocol budgets. Preserve wording and punctuation; remove only navigation/footnote markers with documented extraction rules. Do not cherry-pick based on model scores. Record original revision, extraction bounds and source hash privately. Keep source files, review bundles and labels off GitHub and CI. Use the existing guide docs/m05-independent-review-handoff.md to prepare, template, assemble and score. The actual two readers must work independently and may use pseudonyms; no automatic or invented labels. Require the unchanged per-work 80% resolved fraction, conservative precision and recall, no macro F1 regression and at least 12 agreed important spans. Owner verifies provenance and independence separately. No source or metrics available yet. Do not merge based on this plan.

## Source identity check — 2026-12-10

All six canonical chapter pages were accessible and their permanent-link footers displayed the same revision IDs already proposed above. The oldid-only endpoint was inaccessible to the retrieval tool; this confirms the canonical page/revision mapping, not a separate byte-for-byte download of historical content.

| Chapter | Canonical page | Observed revision |
|---|---|---|
| Viet Nam su luoc I/I/I (Ho Hong Bang) | https://vi.wikisource.org/wiki/Việt_Nam_sử_lược/Quyển_I/Phần_I/Chương_I | 100834 |
| Viet Nam su luoc I/II/V (Bac thuoc lan thu ba) | https://vi.wikisource.org/wiki/Việt_Nam_sử_lược/Quyển_I/Phần_II/Chương_V | 100842 |
| Cha con nghia nang I | https://vi.wikisource.org/wiki/Cha_con_nghĩa_nặng/Chương_I | 9161 |
| Cha con nghia nang II | https://vi.wikisource.org/wiki/Cha_con_nghĩa_nặng/Chương_II | 9162 |
| Nguoi that chi I | https://vi.wikisource.org/wiki/Người_thất_chí/Chương_I | 13610 |
| Nguoi that chi II | https://vi.wikisource.org/wiki/Người_thất_chí/Chương_II | 13611 |

Edition evidence: Viet Nam su luoc volume I index identifies the 1971 Trung Tam Hoc Lieu printing (https://vi.wikisource.org/wiki/Việt_Nam_sử_lược/Quyển_I). Cha con nghia nang discussion identifies Hobieuchanh.com as transcription source (https://vi.wikisource.org/wiki/Thảo_luận:Cha_con_nghĩa_nặng); the work index lists 1929. Nguoi that chi work index lists 1938. Fiction exact printed editions still need verification. The parent work pages display Vietnam public-domain notices and the chapter footers display Creative Commons attribution/share-alike notices; these are source-provided statements, not legal clearance, especially for cross-border use or particular editions. Preserve attribution and applicable terms. Two fiction works share an author; this is a minimum pilot only.

Owner must approve the works/editions and applicable rights basis; choose and record contiguous prose bounds before seeing predictions; document removal of page navigation/footnote markers without altering substantive wording; freeze source digest and record extraction boundaries privately. Historical prose is evaluated for faithful salience, not modern factual accuracy. Obtain two actual independent readers, declare common salience rubric before review if using unified export. No text, labels, source hashes or private reports have been imported here. Do not claim independent review or merge on this source check alone.


## Owner execution checklist — consolidated checkpoint 2026-12-10

Use PR #18 exact c8d87ffeb92a9b930e92c106d16ca383afe6a295 as the preferred next review candidate; PR #17 remains a preserved tested alternative. No new benchmark or model prediction on the proposed corpus has been run.

1. Verify the three works and six chapters above, exact edition/transcription, applicable rights and attribution for the intended use. The source identity checkpoint is not rights clearance. Record approval and date privately; do not mark an unknown edition as verified.
2. Before any model predictions, select one coherent contiguous excerpt per chapter, document exact revision, start/end boundaries and extraction rules; preserve substantive text and punctuation. Use the existing limits (three distinct works, >=2 genres, >=6 chapters, <=512 sentences per work, <=2048 overall), without targeting labels or model scores. Store the multi-work source.json and separate per-work JSON privately.
3. If using shared labels, freeze both protocols first with the candidate's book_real_suite prepare and compression-plan commands. Inform both readers of the common essential-sentence rubric and obtain agreement to use it for both tasks. Prepare two distinct blank templates. Do not send model predictions or another reader's labels.
4. Reader instructions (Vietnamese): Đọc toàn bộ đoạn văn theo thứ tự. Với mỗi câu, chọn important nếu câu chứa ý chính thiết yếu để hiểu đoạn; other nếu câu chỉ là chi tiết phụ; uncertain nếu chưa thể quyết định. Không bắt buộc số lượng nhãn important, không sửa câu hoặc mã câu, không xem đáp án của người khác. Gửi lại tệp riêng sau khi điền đủ tất cả câu.
5. Arrange an approved private execution environment. Existing CLI is disabled in GitHub Actions; do not use hosted CI for real source or labels. Use the candidate's assembly, score, compression-export, validate and compare commands in docs/m05-independent-review-handoff.md. Verify all source/reader evidence separately. Preserve both full original submissions, frozen digests, plan and reports privately.
6. Check the unchanged gates and record only appropriate sanitized aggregate results plus owner verification in Issue #9. Do not post source text, reviewer identities or labels. The known original RRF failure remains separate. No merge until all mandatory gates are satisfied and fresh exact-head checks pass.

Owner response needed (not yet received): confirmed source editions and rights basis; two actual independent reviewers arranged; approved private execution environment. A statement of intent alone does not count as completed review or rights proof.


## Preliminary rights screen — not owner approval or legal opinion (2026-12-11)

The proposed pilot has three distinct works and six fixed Wikisource revisions (two historical chapters from *Việt Nam sử lược* by Trần Trọng Kim, two chapters each from *Cha con nghĩa nặng* and *Người thất chí* by Hồ Biểu Chánh). A preliminary public-source screen supports the underlying works as plausible public-domain candidates in Vietnam:

- Vietnam's consolidated IP Law Article 27(b)-(c): ordinary literary works are protected for the author's life plus 50 years; the term expires at 24:00 on December 31 of the expiry year. Official consolidated text: https://congbao.chinhphu.vn/tai-ve-van-ban-so-11-vbhn-vpqh-38786-43592#page=23 .
- Trần Trọng Kim (1883–1953), Vietnam National Museum of History: https://baotanglichsu.vn/VI/Articles/3097/19449/su-thanh-lap-chinh-phu-tran-trong-kim-1945.html . If the ordinary literary-work rule applies and there is no co-author/special category, economic-rights term ended 31 Dec 2003.
- Hồ Biểu Chánh (1885–1958), VnExpress (2024) and a Ho Chi Minh City university journal: https://vnexpress.net/ho-bieu-chanh-van-tai-dau-the-ky-20-4745123.html ; https://scholar.dlu.edu.vn/thuvienso/bitstream/DLU123456789/150586/1/CVv495S12021064.pdf . Under the same conditions, term ended 31 Dec 2008.
- Wikisource Vietnamese policy requires public-domain or compatible free-licensed source content and page-level source/license indication; member contributions default to CC BY-SA/GFDL absent another notice: https://vi.wikisource.org/wiki/Wikisource:Quy_định_bản_quyền .

This does not establish rights in the exact page revision, a later edition, scan, transcription, editorial additions or a derivative contribution. The six oldid pages could not be independently inspected in this audit. No source text was downloaded, frozen, or submitted to a model. Moral rights remain relevant: preserve attribution and do not distort the work. Confirm applicable rights in every jurisdiction of intended use. Owner must approve exact editions/revisions and source boundaries before freeze and blind review. This is a screening note, not legal advice or final clearance.

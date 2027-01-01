version: 1.0.45
---
The source code that is new in this version was reviewed by OpenAI Codex, an AI tool of another vendor than the one used in development. Model gpt-6-astra did the review (gpt-6.3-astra declined it) and gpt-6.3-astra checked the corrections. Codex read the public source without running it. This is an AI source code review, not a penetration test and not an assessment by a certified laboratory. The complete source was reviewed for 1.0.44; that result is in the report of 1.0.44.

| | |
| --- | --- |
| Date | 2027-01-01 |
| Scope | everything that changed since 1.0.44 (graphics cards and motherboards, cables found automatically, doors in the floor plan, web UI); authorization and input handling of racks, locations, wiring, cards, exports and the related AI and MCP tools |
| Reported | 5 findings: 0 critical, 0 high, 5 medium |
| Corrected in this version | 4, and one in part |
| Documented choices, not changed | the names of the unit, location and rack that an object belongs to are shown with the object; the reason is in SECURITY.md. Details of a rack that the reader may not open are no longer given |
| Follow-up | the corrections were checked twice, which reported 9 more points (4 medium, 5 low), 7 of them about cables found automatically; all are corrected. The corrections from the last check are covered by automated tests and were not reviewed again |

Not covered: the application was not run during the review, third-party packages were not read (see the dependency check), and parts of large files were read only where they concern the areas above.
--- zh-TW
這一版新增與改動的原始碼由 OpenAI Codex 執行獨立的 AI 源碼審查；它跟開發時使用的 AI 工具是不同廠商。審查用的是 gpt-6-astra（gpt-6.3-astra 拒絕執行），修正的部分由 gpt-6.3-astra 複查。審查時只讀公開的原始碼，沒有執行程式。這是 AI 源碼審查，不是滲透測試，也不是認證實驗室的評估。全部原始碼的審查在 1.0.44 做過，結果在 1.0.44 的報告裡。

| | |
| --- | --- |
| 日期 | 2027-01-01 |
| 範圍 | 1.0.44 之後的所有改動（顯示卡與主機板、自動找出的接線、平面圖的門、網頁介面）；機櫃、地點、接線、擴充卡、匯出，以及相關 AI 與 MCP 工具的授權與輸入處理 |
| 提出 | 5 項：嚴重 0、高 0、中 5 |
| 這一版修正 | 4 項，另 1 項部分修正 |
| 已寫明的設計，不改 | 物件所屬的單位、地點、機櫃，名稱會跟著物件顯示；理由寫在 SECURITY.md。讀者看不到的機櫃不再提供詳細資料 |
| 複查 | 修正的部分再複查兩次，又提出 9 項（中 4、低 5），其中 7 項跟自動找出的接線有關，全部已修正。最後一次提出的修正有自動測試，沒有再送審一次 |

沒有涵蓋：審查時沒有執行程式；沒有閱讀第三方套件（見相依套件檢查）；很大的檔案只讀跟上述範圍有關的部分。

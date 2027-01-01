version: 1.0.44
---
The source code of this version was reviewed in two rounds by OpenAI Codex, an AI tool of another vendor than the one used in development. Model gpt-6-astra reviewed both times; gpt-6.3-astra did the follow-up of the first round and declined the second, which covered the finished version. Codex read the public source without running it. This is an AI source code review, not a penetration test and not an assessment by a certified laboratory.

| | |
| --- | --- |
| Date | 2027-01-01 |
| Scope | sign-in and sessions; authorization (two parts); AI and MCP; secrets, certificates and backups; remote consoles; agents and relay nodes; outbound connections and parsers; web UI; installation, deployment and database access; what is new in this version |
| Reported | 85 different findings: 0 critical, 10 high, 55 medium, 15 low, 5 informational |
| Corrected in this version | 78 |
| Corrected in part | 1 high: an upgrade no longer runs Python of the service account as root, but the upgrade script and the build of the web UI still run as root from a directory that belongs to the service account |
| Documented choices, not changed | 1 medium (the page of a device shows its own addresses and place) and 5 informational; the reasons are in SECURITY.md or in the documentation |
| Follow-up | the corrections were reviewed again in four checks, which reported 19 more findings in the corrections or in similar places (6 high, 10 medium, 3 low); all are corrected. The corrections from the last check are covered by automated tests and were not reviewed again |

Not covered: the application was not run during the review, third-party packages were not read (see the dependency check), and parts of large files were read only where they concern the areas above.
--- zh-TW
這一版的原始碼由 OpenAI Codex 執行兩輪獨立的 AI 源碼審查；它跟開發時使用的 AI 工具是不同廠商。兩輪審查用的都是 gpt-6-astra；gpt-6.3-astra 做了第一輪的複查，第二輪（審查完成後的版本）則拒絕執行。審查時只讀公開的原始碼，沒有執行程式。這是 AI 源碼審查，不是滲透測試，也不是認證實驗室的評估。

| | |
| --- | --- |
| 日期 | 2027-01-01 |
| 範圍 | 登入與工作階段；授權（兩部分）；AI 與 MCP；密鑰、憑證與備份；遠端主控台；代理與轉送節點；對外連線與解析；網頁介面；安裝、部署與資料庫存取；這一版的新功能 |
| 提出 | 85 項不同的問題：嚴重 0、高 10、中 55、低 15、資訊 5 |
| 這一版修正 | 78 項 |
| 部分修正 | 高 1 項：升級時不再以 root 執行服務帳號的 Python，但升級腳本與網頁介面的建置仍然以 root 在服務帳號擁有的目錄裡執行 |
| 已寫明的設計，不改 | 中 1 項（裝置頁會顯示這台裝置自己的位址與位置）與資訊 5 項；理由寫在 SECURITY.md 或文件 |
| 複查 | 修正的部分再審查四次，在修正本身或類似的地方又提出 19 項（高 6、中 10、低 3），全部已修正。最後一次提出的修正有自動測試，沒有再送審一次 |

沒有涵蓋：審查時沒有執行程式；沒有閱讀第三方套件（見相依套件檢查）；很大的檔案只讀跟上述範圍有關的部分。

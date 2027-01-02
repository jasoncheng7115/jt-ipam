version: 1.0.46
---
The source code that is new in this version was reviewed by OpenAI Codex, an AI tool of another vendor than the one used in development. Model gpt-6.3-astra did the review and checked the corrections. Codex read the public source without running it. This is an AI source code review, not a penetration test and not an assessment by a certified laboratory. The complete source was reviewed for 1.0.44; that result is in the report of 1.0.44.

| | |
| --- | --- |
| Date | 2027-01-02 |
| Scope | everything that changed since 1.0.45: import and export of the whole system, upgrade steps (nginx settings, comparison of the data before and after), background tasks, wiring diagram, motherboards and expansion cards, pinned items, web UI |
| Reported | 23 findings: 0 critical, 0 high, 13 medium, 10 low |
| Follow-up | the corrections were checked nine times. The first eight checks reported 80 more points (3 high, 47 medium, 28 low, 2 notes), most of them about rare cases of the system import and of the nginx step; the ninth reported none. One later change of the upgrade script (service account) was checked three times more: 2 points (medium), both corrected and covered by automated tests, then none |
| Corrected in this version | all, except the choices below |
| Documented choices, not changed | pinned items and preferences are saved as a whole list; an nginx site that the upgrade cannot read with certainty stays as it is and the administrator gets a hint; for two old data clean-ups (migrations 0124 and 0220) the upgrade check accepts the cleared value without working out again why it was cleared |

Not covered: the application was not run during the review, third-party packages were not read (see the dependency check), and parts of large files were read only where they concern the areas above.
--- zh-TW
這一版新增與改動的原始碼由 OpenAI Codex 執行獨立的 AI 源碼審查；它跟開發時使用的 AI 工具是不同廠商。審查與修正後的複查都用 gpt-6.3-astra。審查時只讀公開的原始碼，沒有執行程式。這是 AI 源碼審查，不是滲透測試，也不是認證實驗室的評估。全部原始碼的審查在 1.0.44 做過，結果在 1.0.44 的報告裡。

| | |
| --- | --- |
| 日期 | 2027-01-02 |
| 範圍 | 1.0.45 之後的所有改動：整套系統的匯入與匯出、升級步驟（nginx 設定、升級前後的資料核對）、背景作業、接線圖、主機板與擴充卡、釘選、網頁介面 |
| 提出 | 23 項：嚴重 0、高 0、中 13、低 10 |
| 複查 | 修正的部分再複查九次。前八次又提出 80 項（高 3、中 47、低 28、備註 2），多半是系統匯入與 nginx 步驟的少見情況；第九次沒有再提出。之後升級腳本改了一處（服務帳號），再複查三次：提出 2 項（中），都已修正並有自動測試，最後一次沒有再提出 |
| 這一版修正 | 全部，下列設計除外 |
| 已寫明的設計，不改 | 釘選與偏好設定以整份清單儲存；升級時沒有把握讀懂的 nginx 設定維持原樣，並提示管理員；兩項舊的資料清理（遷移 0124 與 0220），升級核對接受清掉的值，不重新推算清掉的理由 |

沒有涵蓋：審查時沒有執行程式；沒有閱讀第三方套件（見相依套件檢查）；很大的檔案只讀跟上述範圍有關的部分。

# 變更記錄

本檔記錄專案所有重要變更，格式大致依循
[Keep a Changelog](https://keepachangelog.com/)；版本對應
`frontend/package.json` / `backend/app/version.py`。

## [1.0.37] - 2026-12-29

### 新增
- **機櫃支援直立安裝**（遷移 0282）：長條 PDU 裝在機櫃側邊的走線空間，不佔 U 位。
  - 在裝置表單選「直立在側邊」，或在機櫃圖側邊的走線空間按加號。可以設定哪一側、第幾排、下緣在第幾 U、長度與電源線出口的方向。
  - 每一側最多三排。機櫃圖、匯出、對外嵌入的圖片與 AI 助理都認得這個位置。比機櫃長的 PDU 照實記錄並標示。
- **桌上型設備可以立起來擺**：Mac mini、DGX Spark 這類設備勾選「立起來擺」，機櫃圖就畫成直立的。
- **層架上與並排的裝置也有擬真圖**：放在層架、KALLAX 或同一個 U 位並排的裝置，照實際大小畫，底部貼著層板。
- **更多型號與設備圖**
  - 電源：FT、Powercom、IDEAL、Delta、Ablerex、SUNBOX、Aten。
  - 郵件安全與歸檔：Softnext、Cellopoint、Openfind、HGiga、Nusoft、AboCom。
  - 對照照片重畫：Apple、DGX Spark 同級的機器、Shuttle、Ubiquiti、Mellanox SX6012，以及許多 Cisco、HPE、Aruba、Dell、Juniper、Fortinet、Palo Alto、Arista、Extreme、Huawei、APC、Eaton、工業網路與儲存設備的型號。
  - 艾訊（Axiomtek）補上一百多個型號，既有型號依規格書更正。
  - 廠牌清單多了獨立的 Aruba。
  - 再逐一對照照片量測約一千個型號：AIC、Infortrend、ASUS、ASRock Rack、Gigabyte、Chenbro、QCT、NetApp、Everpure、Nvidia、ASUSTOR、QNAP、Synology 等；全部設備圖做第二、三輪比對，更正約 600 處。
  - 約 9,600 款網路攝影機照各廠牌的實際外殼畫，不再只用通用外形：Vivotek、LILIN、AVTech、GeoVision、Hikvision、Dahua、Uniview、TVT、i-PRO、Bosch、Sony、Hanwha、Reolink、VIGI 等。背面看不到實物的仍是通用畫法。
  - 約 430 個只畫了一面的型號補上另一面。
  - 128 款機架式機箱的外接槽畫在實際位置，89 款有門或面板的畫成可拆的前蓋板。
- **更多前蓋板**：Dell 12G、13G 與 17G PowerEdge、VxRail、PowerProtect DP4400、PowerVault ME4、ME5 與 MD 系列、DR4100、NX3240，以及 Cohesity C5000。裝上時從開口看得到後面的硬碟。
- **5.25 吋與 3.5 吋外接槽可以選配件**（遷移 0281）：和擴充卡一樣，在裝置頁的「擴充槽」選擇裝了什麼，只有管理員能改。
  - **內建配件**：常見的 2.5 吋、3.5 吋硬碟抽取架、光碟機，以及 GeneSys 的抽取架與內部轉接架，共 52 種。
  - **快速自訂**：填幾顆、多大、占幾槽。
  - **占 2 到 3 槽的配件**：後面的槽會標示被哪個配件占著；槽數不夠或已經有東西時會擋下，並說明是哪一槽。
  - **畫在設備圖上**：抽取匣、鎖與指示燈照實物的樣子畫，擬真圖、線稿與機櫃圖都有。
- **GeneSys 桌上型機箱**：新增 MINI-201B、MINI-205B、MINI-206B、MINI-204B-USB3、MICRO-101B-USB3。

### 變更
- 官網首頁介紹擬真設備圖與新的機房平面圖，附三種語言的截圖。
- **看得到選用的型號**：機櫃圖的提示卡與裝置頁顯示從型號庫選的型號，整合回報的文字另外列出。
- **高的設備**正面與背面左右並排顯示，高度不同的圖底部對齊。
- 選型號的下拉選單變寬，看得到完整名稱；裝置頁右上的小機櫃用滿資料旁邊的高度。
- **GeneSys 桌上型機箱重畫**：MINI-202B、203B、204B、207B、MICRO-100B 到 103B 與 ATX-100B 的正面與背面照實機照片量測，並補上重量、擴充槽與外接槽。
  - **MINI-203B 的電源**：背面可以選 1U Flex 或 PS2。
  - **MICRO-100B 的門**：門算前蓋板，可以選有沒有裝；不裝就看得到 5.25 吋槽。
- **GeneSys 機架式機箱**：C238B、C260B、C330B、C335B、C338B、C430B、C440B、C480G、E266B、E266LB 與 ATX-101B 面板上看得到的外接槽，圖上可以直接點來裝配件。
- **「正面硬碟配置」改名「正面配置」**，背面也一樣，因為現在也用來選電源。

### 修正
- **網頁載入更快**
  - nginx 現在會壓縮前端的程式檔。升級時自動加上設定；自己設過 gzip 的站台不改。
  - 設備圖的資料依廠牌分開，畫面用到哪個廠牌才下載那一份：以前一次要 15 MB，現在先下載約 0.1 MB，每個廠牌再加約 0.02 到 0.2 MB。
  - 找型號的圖也比較快。
- **裝置頁右上的小機櫃**：80 公分寬的機櫃不再超出卡片右緣。
- **手機版面**：卡片的左右留白恢復成較窄的設定，內容寬一些。
- **設備圖的電源插座維持實物的比例**，方向也跟實機一樣；八字形、三葉形、美規 20 A 與鎖定式的插座有自己的形狀。
- 裝置頁連接埠表格的欄位不再重疊。
- **解密備份**：系統的 Python 沒有 `cryptography` 套件時，手冊上的指令也能用：改用 jt-ipam 自己的 Python，沒有的話會說明要裝什麼。
- **型號的插槽名稱**：很長又重複的名稱不再拖慢處理。

## [1.0.36] - 2026-12-28

### 新增
- **機房平面圖重新設計**（遷移 0280）：沒有底圖也能用，填上房間的寬與深，機櫃就照真實大小與朝向畫出來。
  - **真實比例**：60 公分地板格線、公尺尺標，拖拉時顯示跟旁邊相距幾公分。底圖改成選用，可以調淡；原本有底圖的平面圖，機櫃位置不變，補上房間尺寸後才改成真實大小。
  - **一眼看出狀況**：機櫃可以依 U 使用率、電力負載、有沒有問題、類型上色並附圖例；有裝置離線或異常的機櫃一律標出數量。
  - **找裝置在哪裡**：輸入機櫃或裝置名稱，符合的機櫃亮起來。滑過看重點，點一下看摘要，再按「打開機櫃」。
  - **編輯更順手**：滾輪與兩指縮放、多選一起移動、對齊、平均分布、排成一列、輸入角度、方向鍵微調、復原與重做。重疊的機櫃會標紅框。
  - **自動排列**：設定每排幾台與走道寬度，正面對正面一次排好，可以標示冷熱通道，放不下時自動加大房間。
  - **房間物件**：門、牆、柱子、冷氣、配電盤、UPS、冷熱通道與文字。
  - **匯出與列印**：PNG、SVG 或直接列印，附標題與圖例。
  - **手機**：可以縮放、點選看摘要，也能放置、拖拉與旋轉機櫃。
- **裝置可以記錄擴充卡**（遷移 0277）：裝置詳細資料多了「擴充槽」，看得到每一槽裝了哪張卡、有哪些連接埠、線接到哪裡。安裝、拆下、更換與換槽目前只限管理員。
  - **選卡**：常用（站台用過的與內建的網路卡、BOSS、SAS、顯示卡）、型號庫，或快速自訂（幾個埠、哪種接頭）。
  - **套用前先看影響**：會新增、改名、刪除哪些連接埠，有哪些線受影響，看過才套用。
  - **對應現有的連接埠**：系統已經有的埠可以對應到卡上，保留原本的名稱；同名的自動對應，MAC 連號的列為建議。
  - **線不會無聲消失**：拆下時接著線的埠與線預設留下，選「連線一起刪除」才刪。換槽與更換時線跟著同一孔走。
  - **整合同步不會刪掉卡上的埠**：LibreNMS、Hyper-V 與佈線推斷清除舊埠時都會跳過。
- **設備圖畫出擴充卡**：Dell PowerEdge R640、R740、R750、HPE DL380 Gen10 與 Cisco Catalyst 9300、9200 的插槽依實機重新定位，裝了什麼卡就畫什麼卡，機櫃圖也一樣；滑過插孔會顯示連接埠名稱與對端。
- **型號可以編輯擴充槽**：自訂型號時一行寫一個插槽，之後就能在裝置上裝卡。
- **再畫約 3,860 個型號的設備圖**：機架式型號仍依規格自動排版的，從約 2,700 個降到 13 個。桌上型、迷你主機、導軌式設備、排插、不斷電系統、NAS、直立式伺服器、刀鋒模組與主機板也都畫了，只剩約 45 個找不到可用圖片的型號。攝影機、無線基地台、電話與印表機維持外形圖。
  - **桌上型設備**：TP-Link、Ubiquiti、MikroTik、AVM FRITZ!Box、DrayTek、D-Link、Cisco、Palo Alto、Netgear、Zyxel、Protectli、Peplink、Sophos 等廠牌的路由器、交換器與防火牆，外殼顏色與比例照實機畫。
  - **Arista、Extreme、Juniper**：依實機正反面重畫，背面看得出風扇模組的顏色（紅、藍、橘標示風向）。
  - **Cisco**：Catalyst 4500、6500、9400、9600 與 Nexus 7000、7700、9500 機箱，ISR、ASR、Firepower、ASA、ME 系列、工業級 IE 系列、8000 系列與 Meraki MS130。
  - **伺服器與儲存**：ASUS、AIC、Dell 刀鋒機箱，Infortrend、IBM Storwize、TrueNAS、ASUSTOR、Hitachi VSP、Huawei Dorado、Dell Data Domain、HPE 3PAR。
  - **網路與資安**：HPE 與 Aruba、Juniper MX 與 PTX、H3C、Edgecore、UfiSpace、Palo Alto、Check Point、SonicWall、Opengear、Lantronix、MikroTik、TRENDnet、Ciena、Nokia、Eltex、FS、Brocade MLXe、Nexcom。
  - **工業與機箱**：Rockwell、安勤（Avalue）、Chenbro、SilverStone、SEL、Phoenix Contact，以及研華工業電腦。
  - **電力與遠端管理**：APC、CyberPower、Vertiv、Raritan、Eaton 的排插、切換器與不斷電系統，WTI 與 Avocent 主控台伺服器。
  - **導軌式與迷你主機**：Moxa、Siemens、Phoenix Contact、PLANET、EtherWAN、Allied Telesis、Rockwell ControlLogix、Shelly、LEX、安勤、浩鑫（Shuttle）。
  - **直立排插**：Raritan、APC、Server Technology、Panduit、Eaton 等，每個插座都在實際的位置。
  - **模組與主機板**：刀鋒伺服器，NetApp、HPE、Dell 的儲存控制器，Supermicro 節點與主機板，Raspberry Pi。
- **電源可抽換的型號也會建立電源埠**：Dell R740、R750，Cisco C9300，HPE DL380 Gen10 等約 1,980 個型號，規格只列電源插槽、沒列電源，以前套用後沒有電源埠可以接線。
  - **一個插槽一個電源埠**：選型號時可以把數量改成實際裝的顆數。
  - **已經建立的裝置**：編輯裝置、重新選一次型號再儲存，就會補上電源埠；已經有電源埠的不會多加。
- **型號庫收錄擴充卡與電源模組**（遷移 0276）：約 2,160 種網路卡、交換器上行模組與電源，跟著型號庫每週更新，給之後的擴充卡功能使用。
  - **插槽資料更完整**：每個插槽記下種類、位置、全高或半高。改過規格的型號只補插槽，其他規格不動。
  - **離線更新**：舊版匯出的型號庫檔案仍可匯入；新版匯出的檔案，要先把離線主機升級才能匯入。
- **型號庫有兩個更新來源**：NetBox 社群的型號庫，加上 GitHub 上的 jt-ipam 專案。
  - **不必等升級**：jt-ipam 新補的型號與更正，每週檢查時就會收到。
  - **各自更新**：一個來源連不到，不影響另一個。型號頁列出兩個來源與各自的資料日期。
- **點設備圖可以放大**：型號頁與型號庫都可以，放大後看得到正面、背面，有前蓋板的也看得到蓋上的樣子。
- **機櫃名稱對齊機櫃本體**：整排機櫃與儀表板上的名稱置中在機櫃上方，不受左側 U 編號與右側群組標籤影響；裝置頁右上的機櫃縮圖一律縮到整張看得到。
- **每台裝置的頁面都看得到設備圖**：有連到型號的裝置都顯示正面與背面，有擴充槽的在圖下方列出每一槽。
- **裝置頁直接開啟遠端管理介面**（遷移 0279）：iDRAC、iLO、XCC、IPMI、Intel vPro 等，點了就在新分頁開啟它的網頁。
  - **自己填**：編輯裝置的「遠端管理位址」，可以填 IP、主機名稱或網址。獨立的管理網段、jt-ipam 連不到或沒有登錄的位址都可以填。
  - **自動帶出**：IP 記錄裡看得出是這台的管理介面時一起列出，例如名稱是 `esx01-idrac`、`idrac-服務編號`，或 MAC 與這台的 iDRAC 埠相同。
  - **其他地方**：裝置清單可以加上這一欄，匯入與匯出也有；IP 變更評估會提醒填了舊位址的裝置。
- **伺服器可以選硬碟配置**：同一型號有好幾種機箱時（例如 24 × 2.5 吋或 12 × 3.5 吋），在裝置頁的圖上方或編輯視窗選，機櫃圖跟著換。
- **型號頁的裝置數可以點**：直接列出使用這個型號的裝置。
- **瀏覽型號庫多了縮圖檢視**：可以在清單與縮圖之間切換，瀏覽器會記住選擇。
- **指定位置的設備圖寫法**：每個零件可以照實機量到的位置擺放，圓形與大圓角的外殼也畫得出來。
- **型號庫的每週更新會自動審核**：不需要人工確認，看起來不合理的更新不收，保留原本的資料。
  - **檢查什麼**：高度、連接埠數、電源、插座、插槽、重量與功率，以及會不會改掉 jt-ipam 查證過的規格。
  - **看得到原因**：沒通過的列在「裝置 → 型號」上方。型號庫之後改好了，會自動收進來。
  - **授權**：jt-ipam 自己補的型號與更正以 CC0 釋出。
- **型號庫再加 26 個儲存設備型號**：NetApp ASA 與 StorageGRID、IBM Storwize 與磁帶機、Hitachi VSP G 與 F 系列、Huawei OceanStor。
- **型號庫再加約 660 個型號**：Synology 與 QNAP 的機架式與桌上型 NAS、TrueNAS M、R、F、H 系列與擴充櫃、CASwell 與 Deciso 防火牆平台，以及 ATEN、KINAN、Rextron 的 KVM 切換器與機櫃螢幕抽屜。
- **收錄 2026 年第四季推出的 121 個新型號**，都附設備圖：
  - **網路與資安**：Zyxel GS1915 v2 系列與 CX3800、MikroTik RB6011 與 CRS306、Ubiquiti 工業級交換器與基地台、Sophos XGS 2380 到 5580、WatchGuard T175、Peplink、Teltonika、DrayTek。
  - **伺服器與儲存**：HPE DL525 與 DL585a Gen13、Lenovo SR755 與 SC755 V5、DE6500 與 DE6800，Synology PAS3600、QNAP、TerraMaster、Buffalo TeraStation。
  - **工業電腦**：研華、Cincoze。
- **補齊 485 個缺漏的型號**，都附設備圖：
  - **交換器**：D-Link DGS-1510（含 -28X）、1210、3130、3630 與 DXS 系列，Netgear M4250、M4300、M4350，TP-Link Omada，PLANET，Zyxel、MikroTik、Ubiquiti、EnGenius、Edimax 與 HPE Aruba。
  - **迷你電腦**：Minisforum、GEEKOM、Beelink、GMKtec、ASUS NUC、Intel NUC。
- **機櫃圖工具列多了兩個設定**，選擇記在自己的瀏覽器，匯出的圖也跟著：
  - **隱藏群組**：收起機櫃右邊的裝置群組括線與標籤。
  - **名稱靠左、置中、靠右**：沒選過就照系統設定的全站預設。
- **滑過擴充槽就知道能裝什麼**：空插槽旁彈出可以裝的卡共幾種、各類型幾種；已經裝卡的，列出那張卡、連接埠與線的對端。
- **設備圖依實機照片與原廠圖面逐一重畫**：每個零件照量到的位置擺放，正面、背面、顏色與插孔排列都對過。
  - **網路與資安**：Cisco、Arista、Extreme、Juniper、HPE Aruba、Fortinet、CASwell、Deciso、ShareTech。
  - **伺服器與儲存**：Dell PowerEdge 與儲存設備、HPE ProLiant、Supermicro、Lenovo ThinkSystem、TrueNAS、Synology、QNAP。
  - **電力、KVM 與工業電腦**：APC、CyberPower、Eaton、ATEN、KINAN、Shuttle、LEX、研華、安勤。
  - **路由器與無線**：DrayTek、Ubiquiti、MikroTik、TP-Link、Zyxel、D-Link、LANCOM、TRENDnet、Netgear、Cambium，各型攝影機的外形也逐型核對。
- **型號帶出規劃用電**：型號頁多了「規劃用電」欄，選型號後自動帶入，不用自己查。
  - **來源寫清楚**：有原廠標示的最大耗電就用它；沒有的用電源額定推估，畫面會註明。
  - **自己填的優先**：你改過的數字不會被型號庫更新蓋掉。
  - **套用到裝置**：原廠數字與自己填的會帶進裝置的規劃用電；推估值不帶，免得當成實際負載。
- **蓋板看得到這一台真正的硬碟**：Dell 六角框等鏤空的前蓋板，後面顯示的硬碟跟著硬碟配置走，不再是固定的直條。
- **放大設備圖可以切換硬碟配置**：同一型號有好幾種機箱時，在視窗上方選，正面、背面與蓋板一起換。
- **每個擴充槽都能在圖上點**：再把約 340 個型號的插槽對到圖上的位置；還標不出位置的插槽，在圖下方列成一排，一樣可以點。
- **高的設備正面與背面左右並排**：無線基地台、NAS、直立主機、帶天線的路由器放大後不再上下疊出一大片空白，畫面窄時才上下排。

### 修正
- **滑過機櫃裡的裝置看不到外框**：外框以前被設備圖蓋住，現在畫在最上面，框住整台。
- **儀表板的機櫃滑過時少了上緣的框線**；窄機櫃的名稱被切掉一個字、底下多出捲軸也一併改好。
- **網路孔的接點與外框比例**：小尺寸設備圖上的 RJ45 接點不再擠出孔外；DGX Spark 正背面依實機照片重畫。
- **遠端管理位址填錯時的訊息**：改成說明可以填什麼，不再顯示程式的英文訊息。
- **Sunshine 連線結束後，Linux PC 一直沒有聲音**：連線開始時螢幕關著，或 Sunshine 中途被重新啟動，它不會把聲音切回來。
  - **自動切回**：沒有人連線時，PC 上的看守服務把聲音切回原本的裝置；連線中不會更動。
  - **套用方式**：在 PC 上再執行一次「Sunshine 設定」裡的 Linux 自動設定指令。
- **型號庫每週更新改成只問型號那個資料夾的清單**：整個上游儲存庫的檔案清單快到 GitHub 一次 7 MB 的上限，超過後每週更新會失敗。以後型號資料夾的清單也太長時，會改成只問有變動的廠牌。
- **光纖面板**：被動光纖面板與波長濾波器的光纖埠畫成有顏色的耦合器，並對到埠的名稱。
- **只看過一面的設備圖**：另一面照規格補上還沒畫到的連接埠與電源，也不會重複畫。
- **插座與電源**：圖上標了名稱的插座依名稱對應；導軌式設備的兩路電源接在同一個端子台時，兩路都對到那個端子台。
- **有 USB 充電孔的設備**，電源插座能對到圖上的位置。
- **R640、R750 補上插槽**：型號庫少了 R640 的 NDC 與兩個電源插槽、R750 的 BOSS 插槽，已補上。
- **型號庫規格更正**：下列型號的上游資料有誤，已對照原廠文件改正。
  - **高度**：Cisco Catalyst 4503 為 7U、ASA 5585-X 為 2U、IE-4010 為 1U；HPE 外接 LTO 磁帶機是桌上型；Check Point QLS250 與 Certa C400R 為 2U、Adtran Total Access 5000（23 吋）為 9U，APC Back-UPS 450（BN450M）是桌上型；Citrix SDX-14000 為 2U、SEL-2242 機箱為 5U、SEL-451-5 為 3U、MikroTik RB1200 與 Raritan PX2-5205R 為 1U；3Com 3C16792C、Orient SWP-5504POE、Sprinter TX 48 是桌上型，FS IES3110-8TF-R 與 Ericsson GRU0401 是導軌式，Inelt SPI-UPS-33-010 是落地機櫃。
  - **連接埠**：Cisco ME 3750-24TE、N9348Y2C6D、Meraki MS130-12X，HPE 1920S-48G、S5100-24P-EI，Huawei CE5855-48T4S2Q，Juniper QFX3500，Dell PowerEdge T110，Allied Telesis GS970M/10，D-Link DES-1005C、DES-1008D，Eaton EATS16，APC AP7811B；Buffalo TeraStation TS5420 的 10GbE 是 LAN 3；Alcatel-Lucent OS2260-P24，Allied Telesis 8000GS/48，FS FHU-FPP48FLCSMF，ALLNET ALL95100，Palo Alto PA-410R、PA-455R-5G，TP-Link Archer MR550、TL-WR740N v4，Tenda i29，MikroTik hAP lite、RB750r2、PowerBox Pro，FRITZ!Box 7490、6890 LTE、5530，Cisco IR1101，Allied Telesis IE300-12GT 與 IE340（SFP 排在前面），NetApp FAS2650，HPE Virtual Connect Flex-10/10D 與 FlexFabric-20/40 F8，Supermicro X12SCA-5F、SYS-2028TP-HC1R、SYS-6028TP-HTR，D-Link DIS-M100G-SW，QNAP TS-1685，Dell PowerEdge T310。主控台埠：Infoblox TE-805、TE-1410、TE-1420 是 DB9，Patton SN4170、SN4658 與 Zastava-150 是 RJ-45，UniFi Switch Industrial DIN 8 是 USB-C；APC SMX3000HVNC 補上網路卡。
  - **電源插座**：Cisco C891F、CSF220，Ericsson R6672，Chatsworth 12816-701，APC Smart-UPS X 1000VA 230V，Aten PE6108、PE8108，SonicWall TZ250，Nexthop AI NH-4010-F、NH-5010-F，Palo Alto PA-540，Qotom Q330G4，TRENDnet TEG-S50g，Wellink WPE-108，Cisco FPR1010，DrayTek Vigor2860，MikroTik RB750r3、RB951G，SNR ERD-2S，Lanner NCA-4025，MSI CX271-S4056-HE。
  - **插座**：APC BN450M、Bachmann 333.402 都是六個，APC SMT1000 是八個；Raritan PX2-5205R、PX3-5497V、PX3-5516、PX3-5724V，Server Technology PRO3X-C3WG36RL，Panduit P36G18M，Eaton EBAB05 的 C13 與 C19 排列改成實際的順序。
  - **2026 年 12 月再更正約 300 個型號**：Cisco、Arista、HPE、Dell、Juniper、Fortinet、Ubiquiti、Zyxel、D-Link 等的連接埠數量與種類、主控台接頭與電源插座。
- **型號的電源欄是「-」**：約 310 個型號的規格沒列電源（例如 CASwell CAR-6011、Dell PowerVault MD3200），已依原廠圖補上電源插座，套用型號後就有電源埠可以接線。
- **瀏覽型號庫清掉廠牌文字後，清單仍停在那一家**：清掉或改掉左邊的文字，右邊會回到全部廠牌。
- **正面與背面的設備圖大小不一**：帶天線的路由器等兩面高度不同的型號，現在用同一個比例顯示。
- **矮的桌上型設備插孔被壓扁**：Ubiquiti ER-X、Netgear GS108、MikroTik hEX 等約 230 張圖，改成實際的比例。
- **48 埠機種的插孔畫得太小**：Extreme 5320-48P-8XE 與 5320-48T-8XE、Meraki MS390-48P 與 MS390-48UX2、UniFi Switch 48 Gen1 與 48 PoE Gen1 改成正常大小。

## [1.0.35] - 2026-12-27

### 新增
- **機櫃圖畫出可拆的前蓋板**（遷移 0275）：
  - **有蓋板的機種**：Dell PowerEdge 與 Unity、Everpure FlashArray 與 FlashBlade、NetApp AFF 與 FAS、HPE ProLiant、Lenovo ThinkSystem、NVIDIA DGX 等，照各家蓋板的樣式畫。
  - **裝置設定**：裝置編輯多了「前蓋板」，可以設有裝或沒裝；沒設定時照型號預設，隨機附的當作有裝，選購的（例如 Dell）當作沒裝。
  - **機櫃圖切換**：工具列可以一次打開或蓋上全部蓋板，滑到單一台設備上可以只切換那一台。
- **更多設備圖改照實機畫**：
  - **逐一畫的**：再加約 800 個型號，看過原廠照片或手冊才畫，例如 Everpure、DrayTek、NVIDIA DGX、Sophos XGS、WatchGuard、Palo Alto、UniFi。
  - **系列畫法**：約 1,400 個以前依規格自動排版的型號（Cisco Catalyst 與 Nexus、Meraki、Aruba、Extreme、Juniper、Arista、MikroTik、LANCOM、Zyxel、D-Link、QNAP、APC、Eaton 等）改照同系列實機的顏色與排列畫；另外約 1,100 個套用該廠牌的機箱顏色。
  - **背面**：整台同色的網路設備，背面也畫成那個顏色；規格沒寫電源的機架式設備補上電源插座。
- **型號庫再加約 730 個型號**：
  - **NVIDIA**：DGX、Quantum 與 Spectrum 交換器、Jetson，以及各廠的 GB10 桌上型機種。
  - **台灣廠牌**：居易（DrayTek）、眾至（ShareTech）、艾訊（Axiomtek）、瑞祺（CASwell）、浩鑫（Shuttle）、安圖斯（Altos）、凌華（ADLINK）、安勤（Avalue）、友通（DFI）、廣積（IBASE）、新漢（Nexcom）、LEX、廣達 QCT、緯穎、英業達、泰安。
  - **防火牆與網路**：Deciso、Netgate、UniFi、SMC Networks、WatchGuard、Check Point。
  - **機箱與外接盒**：GeneSys 機箱，OWC、ORICO、銀欣、伽利略、STARDOM 等外接磁碟盒。
- **型號庫加入工業電腦與機架式電腦機箱**（166 個型號，規格來自各廠公開的規格頁）：
  - **廠牌**：Advantech、iEi、Siemens、Chenbro、Inter-Tech、Sliger、Rosewill。
  - **設備圖**：正面畫出 5.25 吋與 3.5 吋外接槽、薄型光碟機與抽取槽，背面是直立的擴充槽與電源。
- **型號庫再加 218 個型號**：SilverStone、AIC 機箱，ASRock Rack、Tyan、MSI、AIC 伺服器，Thecus NAS，Edimax、TRENDnet、Repotec 交換器，眾至（ShareTech）、Nexcom、Lanner、CASwell 網路設備，以及 PowerCom 不斷電系統。
- **型號庫再加 110 個儲存設備型號**：NetApp ASA、AFF A1K、FAS70 與 90、StorageGRID，Dell SC 與 PowerVault MD3 系列，IBM FlashSystem 5045 到 9600，Hitachi VSP G 與 One Block，Promise VTrak 與 Vess，以及 HPE 3PAR 9450、Lenovo DE、DM、DG 系列。
- **設備圖記下每個硬碟槽的位置與編號**：編號照各廠牌的習慣（Dell 從 0 由上往下，Synology 從 1 由左往右，Supermicro 由下往上），正面編完接著編背面，給之後的磁碟定位使用。

### 修正
- **同一家廠牌只留一種寫法**：型號庫來源有同廠牌兩三種拼法的情形（例如 GL-iNet 與 GL.iNet），匯入時合併成一種，廠牌清單不再分成兩家；已匯入的型號庫在升級時一起整理。
- **瀏覽型號庫視窗的廠牌區只留底色**，拿掉只有右側一條的框線。
- **設備圖的硬碟槽數量照規格畫**：
  - 2U 的 25 槽機種（例如 Dell PowerStore）以前畫成 24 槽。
  - 4U 48 槽機種（例如 NetApp AFF A800）以前只畫散熱孔，現在畫出兩排硬碟。
  - QNAP 3.5 吋與 2.5 吋混合的機種，正面只畫 3.5 吋槽。
- **全部設備圖與規格逐一核對**（19,338 個型號，由程式比對連接埠、電源、插座、硬碟槽、風扇與高度）：
  - **伺服器與 NAS**：網路孔、管理埠、序列埠、PCIe 槽的數量照規格畫；網路孔做在選購卡上的機種，那個位置畫成空槽。
  - **交換器**：Catalyst 9200、9300、3850 的上行模組畫成空槽；Aruba、Juniper、Huawei、Extreme、Mellanox 等多個系列補上或拿掉管理埠、USB 主控台孔與堆疊埠。
  - **電源**：直流供電的機種畫端子台或 DC 插孔，不再畫成交流插座；大機箱的電源數量照規格。
  - **連接埠**：同一個孔可以跑兩種速率的（Juniper `ge-` 與 `xe-`）只畫一個；刀鋒背板埠沒有實體的孔，不畫。
  - **插座照種類畫**：PDU 與 UPS 的 C13、C19、美規、歐規與鎖定式插座各有自己的外形，C20 輸入畫大孔，切換器（ATS）不再畫出電源模組與風扇。
  - **多節點與雙控制器機種**：Dell C6400、HPE Apollo、Supermicro BigTwin 等的節點畫在背面，正面是硬碟；HPE MSA 與 P2000 照名稱的 LFF 或 SFF 畫出硬碟。
  - **1U 網路設備的擴充模組槽**：畫在連接埠右邊，例如 Catalyst 3850、Check Point 9700、Juniper SSG 140。
  - **磁帶櫃**：正面是磁帶匣與螢幕，磁帶機在背面，不再畫成硬碟。
  - **塔式與 3U 以上的伺服器**：擴充槽是直立的。
  - **Extreme VSP、A10 Thunder 與 Supermicro 交換器**：網路孔移回正面。
  - **工控設備**（Rockwell、Moxa、Siemens 等）：不畫風扇，電源畫成直流端子。
  - **121 個沒有 U 數的型號改用正確外形**：攝影機、刀鋒伺服器與主機板被畫成別的設備（例如 IndigoVision BX400 畫成 UPS）、導軌式交換器畫成桌上型，還有 PoE 供電器、迷你主機、數據機與牆面基地台。既有安裝在升級時一併更正。
- **2,295 種自動排版也逐一看過**，修正如下：
  - **光纖孔被寫成收發器槽的型號**：65 個型號原本看不到光纖孔（Extreme FabricEngine、UfiSpace、Nokia 7250 IXR、Dell Z9332F 等），現在會畫出來，每個孔也能依名稱定位。
  - **新的接頭**：同軸孔畫成圓孔，銅纜配線架背面畫成打線端子。配線架正面與背面用同一個埠名時，是兩個不同的位置。
  - **從型號名稱判斷磁碟槽數**：ASUS RS 與 ESC 伺服器、UGREEN NAS。
  - **連接埠移到背面**：錄影主機、Cisco 資安設備、HP 工作站、Mac Studio、Dell EqualLogic。
  - **使用外接變壓器的小型設備**：兩位數的 FortiGate、MikroTik、Opengear 等畫成直流圓孔，不再畫電源模組與風扇。
  - **路由器的模組槽**：Cisco PIM、NIM、SM、WIC、SPA，Juniper RE、CB 等都會畫出來。
- **寫成 1U 以上的桌上型與導軌設備，改畫成實際的窄外形**（約 560 個型號），放在它佔的 U 數裡，沒有機櫃耳：
  - **桌上型小機器**：約 430 個很輕、孔不多的型號，例如 FortiGate 70G、EdgeRouter X、Meraki MX67、小型 D-Link 交換器。
  - **導軌設備**：Rockwell CompactLogix 與 Stratix、Cisco IE-2000、3000、4000、Moxa EDS。電源畫成端子台。
  - **桌上型 NAS 與迷你主機**：UGREEN、Mac mini、Mac Studio、EliteDesk Mini、ThinkCentre Tiny、Minisforum。
- **連接埠畫在實機所在的那一面**，依原廠文件核對：
  - **桌上型防火牆與分點路由器**：多數 FortiGate、SonicWall TZ、WatchGuard Firebox T、Sophos XGS、Check Point SG、Meraki MX 與 Cisco 800、1100 的連接埠與電源在背面，正面只有型號與燈號。
  - **Cisco ISR 1800 到 4000 系列**：連接埠與模組槽在背面；2811 到 3945、4331 到 4461 的電源插座在正面。HPE MSR1000、MSR3012 到 3024 的連接埠與電源在正面，模組槽在背面。
  - **大型機箱**：Juniper MX 與 EX9200、Cisco ASR 1000、Nexus 7009 與 7010、Arista 7500、HPE 5400 的電源在背面；Cisco Catalyst 9400、Nexus 7700 與 9500、NCS 5500 的電源在正面。Aruba 6400、SwitchBlade x8100、MLXe 的電源模組在正面，電源線插在背面。
  - **主控台伺服器與 KVM**：Avocent 與 Vertiv ACS、Raritan Dominion、Lantronix SLC、Perle IOLAN、Opengear IM7200、CM7100、ACM7000、ATEN KN 系列、Digi CM、Tripp Lite B064 與 B072 的連接埠在背面；Tripp Lite B096 與 B097 的序列埠在正面。
  - **其他設備**：Riverbed SteelHead、Thales Luna HSM、Meinberg LANTIME M300、Avaya IP Office 500、Netgate 8200 與 8300、Cisco 1720、1721、1751 與 AS2511-RJ、Meraki MX67、MX68、MX75、Lantronix EMG、Aruba EdgeConnect EC-XS 與 EC-US。
  - **電源在背面左右兩端**：Arista 7020、7050、7060、7160、7170 與 7280、Nokia 7220 IXR-D、Extreme SLX 9240 與 VSP 7200，風扇在中間。
  - **名稱寫明在哪一面的孔與插座**：`Rear Outlet 3`、`Front USB1`、`PSU front` 照名稱畫在那一面；19 款 Eaton、CyberPower 與 Vertiv PDU 的插座因此移到背面，IBM x3550 與 x3650 的 USB 移到正面。
  - **1U 交換器的風扇模組**：1 到 6 個，照規格的數量畫（原本最多 4 個）。
  - **Juniper 交換器與路由器**：風扇模組數量依原廠硬體指南；EX4650 與 QFX5130-48C 的管理埠與主控台埠在背面，EX2300-24MP 與 48MP 則在正面。
  - **Extreme Networks 4120 到 7830**：風扇模組數量依原廠安裝指南，4120 的管理埠與主控台埠在背面。
  - **NVIDIA 與 Palo Alto Networks**：SN2201、SN3420、SN3700、SN5600、QM9700 與 PA-1400 的風扇模組數量依原廠手冊，PA-415、PA-445 與 PA-455 的電源插座在正面，PA-5400 的電源在背面左右兩端。
  - **Allied Telesis x330、x510、x530 與 x950**：背面的電源插座、通風孔與模組依原廠安裝指南的位置畫。
  - **Fortinet FortiGate**：69 款依原廠快速安裝指南重畫，例如電源插座在兩端（120G、200F、200G、700G）、電源模組在左邊（1200D、1500D、3000D）、備援電源接頭（100D 到 600D）、2U 機種連接埠上方的散熱孔，以及 50G、70F、70G、80E、80F 在背面的連接埠。
  - **Fortinet FortiSwitch、FortiWeb、FortiADC 與 FortiAnalyzer 810G**：背面的連接埠、插座、風扇與電源依原廠快速安裝指南的位置畫；FortiWeb 與 FortiAnalyzer 810G 畫出硬碟槽。
  - **NetApp 與 Lenovo DE、DM、DG 儲存設備**：背面照實際的控制器畫，例如上下兩台控制器（A250、A30、A400）、左右各四個直立擴充槽（A70、A90、A1K），或兩側是風扇模組（60 槽的擴充櫃）。
  - **HPE ProLiant、Apollo、Primera、Alletra、Nimble、3PAR、D2000/D3000 與 StoreOnce**：背面的連接埠、擴充槽與電源逐台依原廠零件指南的位置畫，例如 DL380p Gen8 的 2 顆電源上下排列、DL180 G6 的電源在左側。
  - **Dell PowerEdge（第 9 至 17 代）、Lenovo ThinkSystem 與 System x、Cisco UCS C 系列與 Fujitsu PRIMERGY RX**：背面的連接埠、擴充槽與電源依原廠手冊的位置畫，例如電源在左右兩端（R650、R770、SR650 V4）、並排在右側（R550、R750xs）或在左側（RX2530、C220 M3）。
  - **Dell PowerVault MD 與 ME、SC、PowerStore、Unity 與 PowerScale，IBM FlashSystem、Storwize 與 SAN Volume Controller，Promise VTrak E5000**：背面的控制器、風扇與電源依原廠指南的位置畫。
  - **補上正面硬碟槽**：QCT D43KQ 與 D53XQ、MSI CX270、Supermicro 5019S-M 與 120C-TR、Thomas-Krenn RA1112 與 RI1208、QNAP TVS-EC1580MU、Lenovo SR675 V3 與 SR680a V3。
  - **一個電源做在機身裡、另一個是模組**：31 個型號（Extreme 5420F、Alcatel-Lucent OS6450 等）在模組槽旁邊畫一個電源插座。
  - **上游型號庫裡註明的位置**：Alcatel-Lucent OS6900-X20 與 X40 正面、背面各一個模組槽，Opengear CM7196 正面、背面各 48 個序列埠，FortiSwitch 424E 與 448E 的主控台埠在背面。
  - **備援電源插座**：接外部備援電源的交換器（Meraki MS210、ProCurve 2800 與 2910al、FortiGate 100D 等）畫成一個專用插座加一個電源輸入，不再畫成兩個電源模組。
  - **照各自的手冊重畫**：Opengear OM2200（序列埠、網路孔與主控台埠在正面，8 個 USB 與電源在背面）、Dell PowerConnect 6200 與 N3200、NETGEAR M5300 與 M4350、HPE ProCurve 2600 與 2910al、ICX 6650。
  - **照資料表補上硬碟槽**：FortiAnalyzer 3100G、HPE DL120 Gen7 與 DL320 Gen6、QCT D43K、D44N、D54X 與 D54Q、兩款 Supermicro 24 槽儲存伺服器，原本只畫散熱孔。
  - **Juniper SRX100、110、210、300 與 320**：改成桌上型的實際大小；SRX300 與 SRX320 是外接變壓器供電。
  - **1U 交換器的管理、主控台與堆疊埠**：Juniper EX 與 QFX、Cisco Catalyst 2960、3560、3650、3750、9300 與 C9350、Nexus 3000、Meraki MS、Arista 7050、7060 與 7280、Extreme 5520、5720 與 Summit，照安裝手冊畫在背面。
  - **1U 交換器的模組槽**：48 埠的機種也畫出來，在連接埠旁邊或背面（Aruba 2920、2930M 與 3810M，H3C 與 HPE 5500，x930，Summit X460）。
  - **連接埠在正面的設備**：Stormshield、CASwell、Dell VEP4600、Infoblox TE-800 與 Supermicro 前置 I/O 機種。
  - **只有插槽的機框**（光纖箱、keystone 空板、轉換器機框）：畫出每個插槽，不再是一片空白面板。
- **磁碟槽與電源，再對照型號名稱與規格裡的插槽**：
  - **磁碟槽**：Supermicro 847BE1C4、6049P-E1CR36、640P-E1CR36 畫出 36 槽（正面 24、背面 12），DS2015xs 是 8 槽。
  - **備援電源**：Synology RS822RP+、RS820RP+、RS1221RP+，HPE DL20，Huawei S5731、S5735，PA-850 畫兩個電源。
  - **PowerVault ME4084 與 ME5084**：背面是五個風扇、兩個控制器、兩個電源。
- **九款無線設備不再佔 1U**：Extreme AP4020、LANCOM LN 與 OAP、MikroTik wAP、GL-AR150 原本被寫成 1U 機架式。
- **補上電源插座**：D-Link DGS-1520 與 DXS-1210 共七款。
- **更正型號庫的五筆規格**：Synology RX1217 是 2U（原本寫 1U），RS4021xs+ 是 3U、16 槽（原本寫 1U），RS822+ 是四個 RJ-45（原本寫 SFP），Cisco Catalyst 3850-24S 是 24 個 SFP（原本寫 RJ-45），Yamaha SWX2110-16G 是 16 埠（原本寫 8 埠）。上游日後自己改了，就用上游的。

## [1.0.34] - 2026-12-26

### 新增
- **儀表板的上線狀態數字可以點進去**（客戶：儀表板顯示「未知 1」，在 IP 位址清單找不到是哪一個）：點上線、近期出現、離線或未知，IP 位址清單就只列出那幾筆。清單上也多了燈號篩選，API 可以帶 `live`。

### 修正
- **儀表板與 IP 位址清單改用同一套規則**：有開啟掃描、但從來沒看到過的 IP，以前儀表板算未知、清單卻亮紅燈。現在兩邊都是離線，IP 詳細資料會寫「離線（從未上線）」。
  - **未知**：沒有在偵測，也沒有其他來源最近看到。
  - **近期出現**（黃燈）有自己的數字，不再併在離線裡。戰情室的統計頁也是同樣四個數字。
  - 已歸檔的子網路不算進這些數字，跟清單一致。

## [1.0.33] - 2026-12-26

### 新增
- **轉送節點**（使用者：連線多時要能分擔到別台主機；選用，遷移 0271）：在另一台 Linux 主機裝一個節點，RDP、VNC 與 Sunshine 遠端桌面就由那台轉送，瀏覽器直接連到它。**沒有設定節點時跟以前完全一樣**，全部由 jt-ipam 主機處理。
  - **在網頁上管理**：「管理 → 轉送節點」新增節點、取得安裝指令、看連線與主機負載、中斷某一條連線。
  - **檢查全部通過才能啟用**：版本、元件、憑證，以及從你的瀏覽器實際連到節點一次。
  - **可以指定範圍**：只負責某些區段或子網路，也可以設優先順序與連線上限；條件相同時選負擔最輕的。
  - **節點不能用時**：預設改回 jt-ipam 主機處理，也可以設定成拒絕並說明原因。
  - **安全**：帳號、權限與稽核都還在 jt-ipam，節點只拿得到這一次連線要的內容，不保存密碼。停用帳號、登出或收回權限後，幾秒內就會中斷節點上的連線。
  - **憑證與更新自動處理**：憑證可以用 jt-ipam 保管的，續約後自動換上；節點程式會跟著 jt-ipam 更新，而且只裝有簽章的版本。
- **裝置型號庫**（使用者：要可以自動更新；遷移 0269）：在「裝置 → 型號」，內建一萬八千多個型號，來自 NetBox 社群的公開資料。
  - **新增或編輯裝置時選型號**：自動填廠牌、型號與 U 數，管理員可以一併加好連接埠與電源。
  - **替既有裝置找型號**：列出找得到的，完全相同的先勾好，相近的由你確認；只補空著的 U 數，不改已經填的。
  - **不必先搜尋就能瀏覽**：左邊選廠牌、右邊看型號，可以一次加入多個。編輯裝置、找空位與預留時也有「瀏覽」按鈕。
  - **機櫃圖與型號頁有設備圖**：依規格繪製，可以選擬真、單色線稿或不顯示。型號的編輯畫面與型號庫可以看正面與背面。也可以上傳自己的照片。
    - **涵蓋機型**：主流的伺服器、網路與儲存設備約 800 個型號畫出磁碟槽與插孔的排列，包括 Dell、HPE、Lenovo、Cisco、Supermicro、Huawei、Aruba、Juniper、Arista、Extreme、Fortinet、Palo Alto、MikroTik、Ubiquiti、NetApp、Synology、QNAP 與 IBM。其他型號照規格裡的連接埠、電源與插槽繪製，配色照廠牌。
    - **不是機架式的設備也有自己的樣子**：攝影機（槍型、半球、球型、魚眼等）、無線基地台、桌上型交換器、NAS、直立式 PDU、導軌式設備與印表機等，依型號判斷外形。判斷不出來的攝影機畫成通用的樣子。
    - **機架耳**（遷移 0274）：設備正面兩側的機架耳會蓋在機櫃孔位上，寬度照實際比例。沒裝的設備可以在裝置編輯取消，就只畫機箱。
    - **機櫃背面**：機身與機櫃同深的設備，切到背面會看到它的背板，裝置群組的括線也會一起顯示。
    - **自行繪製**：都是示意圖，不是原廠圖片，也不含廠商商標。
  - **補上社群資料沒有的常見型號**：700 多個，規格來自各廠公開的規格頁，沒有公開的項目就留空。
    - **台灣品牌**：Synology、QNAP、ASUSTOR、QSAN、Infortrend、ASUS、Gigabyte、QCT、Advantech、Axiomtek、Zyxel、D-Link、DrayTek、PLANET、EnGenius、Edgecore、Moxa、ORing、ATEN、CyberPower、Delta 等。
    - **儲存設備**：Everpure（原 Pure Storage）、NetApp、Dell（PowerStore、Unity XT、PowerVault、PowerScale、PowerProtect）、HPE（Alletra、Primera、Nimble、MSA、3PAR）、IBM FlashSystem 與 Storwize、Lenovo ThinkSystem DE 與 DM、Hitachi VSP、Infortrend、TrueNAS 等。
  - **自動偵測型號**：編輯裝置時按「自動偵測」，依 OCS、LibreNMS、SNMP 對這台設備回報的硬體資料，從型號庫找出型號。各來源說法不同時列出來選；對不到時說明看到了什麼。
  - **隱藏名稱**：機櫃圖的「隱藏名稱」把蓋在設備圖上的名稱標籤收起來，沒有設備圖的裝置仍會顯示名稱。
  - **每週自動更新**，只下載有變動的型號。改過規格的型號不會被蓋掉，既有裝置也不會被改動。離線主機可以匯入檔案。
- **機櫃可以選顏色**：標準機櫃與工業機櫃可以選灰色、白色或黑色，在新增或編輯機櫃時設定。畫面、匯出的圖檔與對外嵌入的機櫃圖都會跟著變。預設是灰色，既有機櫃的樣子不變。
- **資產生命週期**（遷移 0273）：裝置多了資產狀態、資產編號、採購日、保固到期日與停止支援日。
  - **狀態**：規劃中、使用中、庫存、已除役。不是「使用中」的會在清單的名稱旁標出來。
  - **到期通知**：保固與停止支援的 90、30、7 天前與當天通知管理員。同一批設備合成一則通知，已除役的不通知。
  - **清單可以篩選** 90 天內到期、已過期與沒有填日期的裝置，也能用資產編號搜尋。
  - **批次設定與匯入**：勾選多台一次設定，或用 CSV、Excel 匯入。
  - AI 對話與 MCP 也能查。
- **機櫃找空位與預留**（遷移 0269）：在「機櫃」頁按「找空位與預留」。
  - **找空位**：輸入需要幾 U、多少瓦，或直接選型號，列出放得下的機櫃與連續空位。電力資料不完整時會寫「無法確定」，不會說成夠用。
  - **預留**：預留的 U 位在機櫃圖上用斜線標出，別的裝置放不進去。可以設期限，到期自動釋放。
  - **設備到了**：點預留的位置選裝置，就放進去並結束預留。
  - AI 對話與 MCP 的機櫃工具也能找空位、看預留。
- **DNS 可以逐台、逐網域授權**（使用者：有了 Cloudflare 整合，要能設定哪些人只能看哪些；遷移 0267）。在「管理 → 權限指派」的進階授權多了三種類型，都只有讀取：
  - **DNS 伺服器**：看得到那一台的全部網域。一個 Cloudflare 帳號就是一台，連同它的 Tunnel。
  - **DNS 網域**：只看得到那一個網域的紀錄、加密與憑證、DNS 異動。看不到 Tunnel，因為 Tunnel 屬於整個帳號。
  - **全域資料**：防火牆、NAT、VPN、虛擬化、VLAN、VRF、憑證與全部 DNS，只能整個給。
  - **每個地方看到的一樣**：DNS 記錄、搜尋、IP 調查、AI 對話與 MCP 都用同一份授權過濾。看得到紀錄、但看不到它指向的 IP 時，會寫「沒有權限檢視」，不會說成沒有對應。
- **防火牆可以逐台授權、虛擬化平台可以逐個叢集授權**（遷移 0268）。以前要讓某人看一台防火牆，只能把「全域資料」整個給他。現在「管理 → 權限指派」的進階授權多了兩種類型，都只有讀取：
  - **防火牆與路由器**：看得到那一台的規則與物件，以及從它同步來的 NAT 規則與站對站 VPN。各家廠牌都可以選。手動建立的 NAT 與 VPN 不屬於任何一台，仍要「全域資料」。
  - **虛擬化平台**：看得到那個叢集的虛擬機與 Proxmox VE 的主機防火牆。
  - **選單只出現看得到的頁面**，搜尋、AI 對話與 MCP 也用同一份授權過濾。規則與網卡上寫的位址照樣顯示，但對應的 IP 記錄與裝置要另外有權限才有連結。
- **「DNS 記錄」頁多了 Cloudflare 的頁籤**：Tunnel、加密與憑證、DNS 異動，內容依授權顯示。沒有 Cloudflare 時畫面不變。
- **Sunshine 遠端桌面會告訴你慢在哪一段**（使用者：畫面不順時要即時看得出是哪裡慢）：連線中點工具列上的 fps 數字。
  - 直接寫出慢在 PC、網路、jt-ipam 伺服器、解碼、顯示或瀏覽器，以及建議的處理方式。
  - 時間軸顯示最近 30 或 120 秒每一段花的時間。
- **Sunshine 遠端桌面可以設定全站的每秒畫面數上限**（使用者：管理員要可以設定最高跑多少 fps）：在系統設定的 Sunshine 卡片，30 到 240，**預設 30**。每台 PC 原本就能各自設定，實際使用兩者較低的；下一次連線開始生效。升級後沒改這一項的站台最高就是 30，要更高請到系統設定調整。

### 變更
- **「全部子網路」這類授權不再附帶防火牆、DNS 等全域資料**：要看全域資料，另外給「全域資料」。
  - 升級時會替原本看得到的帳號與群組自動補上，看得到的範圍不變。匯入舊版的匯出檔時也一樣。
  - 內建角色已包含這一項（部門管理員除外，跟以前一樣）。

### 修正
- **guacd 需要的系統套件清單也要核對過才安裝**：清單跟程式放在同一個下載位置，以前只核對程式。
- **從 IPv6 位址操作時，稽核鏈可能被判成斷掉**：位址的寫法跟資料庫讀回來的不同時，驗證會不通過。
- **Sunshine 遠端桌面的解碼時間有時停在 0**：PC 的畫面時間跳動之後，統計就不再更新。
- **非管理員打不開虛擬化頁**：有權限的帳號以前進去只看到錯誤訊息與空白清單，因為頁面同時讀了只給管理員的連線設定。
- **非管理員的選單有一個點了沒用的「防火牆 (OPNsense)」**：那一頁只給管理員，現在不再列出。
- **NAT 與虛擬化頁讓非管理員按了才被拒絕**：這些異動只有管理員能做，現在其他帳號只看得到「檢視」。
- **物件很多時，權限指派要等很久才打得開**：現在先打開，物件清單在背景載入。
- **權限指派只列得出前 500 個物件**：子網路或裝置更多時，後面的選不到，已授權的也只顯示一段編號。
- **手機上對話框的關閉鈕掉到標題下一行的左邊**：現在回到標題同一行的右邊。
- **Sunshine 的配對資料改成加密保管**：1.0.32 存在 Gateway 的檔案裡，沒有加密，只靠檔案權限保護（安裝文件寫成有加密，是錯的）。
  - 現在加密存在資料庫，用到時才交給 Gateway，用完就刪。
  - 跟著備份與系統匯出走，換主機不必重新配對。
  - 升級時自動搬過來，不必重新配對；舊檔搬完就刪除。

## [1.0.32] - 2026-12-24

### 新增
- **Sunshine 遠端桌面（Beta）**（使用者：用瀏覽器連 Sunshine，用在 3D 繪圖、遊戲這類需要流暢畫面的工作；migration 0265）。在瀏覽器用 PC 做 3D 繪圖、玩遊戲或操作它的桌面，使用者的電腦不用裝程式。預設關閉，在「管理 → 系統設定」打開：
  - **畫面與操作**：最高 120 fps、H.264 / HEVC / AV1；遊戲控制器最多 4 個、含震動；遊戲滑鼠；全螢幕時 Esc 會送進遊戲（瀏覽器支援時）；可以把文字送到 PC（Linux 主機不擅長直接收文字，英數字改用按鍵送出，仍可能偶爾多字或漏字）。
  - **設定一台 PC**：編輯 IP，打開「啟用 Sunshine 遠端桌面」（跟其他主控台一樣的開關），按「Sunshine 設定」，用 PIN 配對（PIN 輸入在 PC 自己的管理頁），選可以開的項目與畫質上限。「檢查」會指出停在哪一步。
  - **權限獨立**：只有名單裡的使用者與群組可以連，系統管理員也要列進去；能看到這個 IP、能用 RDP 或 VNC 都不代表可以連。
  - **中斷與結束分開**：中斷後程式照項目的設定保留，時間到由 jt-ipam 結束，PC 上改過的螢幕（虛擬螢幕）會還原；結束不了會通知管理員。別人用原生 Moonlight 連著時顯示忙碌，不會搶走。
  - **限制與紀錄**：同一台 PC 一次一個人，全站同時 1 到 4 人；閒置與單次時間到會先提醒再中斷；開始、結束、失敗與設定變更都有稽核，不記錄按鍵與畫面。連線紀錄在「連線管理」頁。
  - **網路**：瀏覽器只連 jt-ipam 的 HTTPS，jt-ipam 主機連到 PC；不支援跳板主機與掃描代理中繼。
  - **Sunshine Gateway**：安裝與升級時自動下載 moonlight-web-stream 3.1.0（GPL-3.0-or-later，未修改、獨立服務、只綁本機）並核對雜湊；裝不起來只提示。離線主機用 `--sunshine-tarball`，`doctor` 會列出它的狀態。
  - **IP 變更評估**：改址會影響的項目會列出綁在這個位址上的 Sunshine 配對。
  - **Linux PC 自動設定**（使用者：不可能每次都有人去按允許）：設定視窗提供一行指令，在 PC 上執行一次，KDE 就不再詢問要不要分享畫面；舊版 Sunshine 卡住時會自動重新啟動。可以檢查與還原。
  - **說得出是哪裡不通**：PC 開著但 Sunshine 沒在執行，和連不到 PC 分成兩種訊息。
- **主機名稱查得出為什麼不一致**（使用者：掃描代理回報舊名字，在 jt-ipam 找不到原因）：
  - 「掃描代理」改叫 **DNS 反解（掃描代理）**：這個名稱是查 PTR 紀錄得到的，不是主機自己回報的。
  - 名稱對不上時，IP 頁、調查與匯出直接寫出 **是哪一筆 PTR、在哪台 DNS、那個名稱的正解指到哪裡**；DNS 已經改好、只是還沒再掃到的也會說明。
  - 用已同步的 DNS 紀錄判斷，分不出來就不下結論。DNS 細節只給有全域讀取權限的人；IP 上勾了忽略 PTR 就不提醒。
- **NAT 規則多了「對外位址」欄**：OPNsense、pfSense、FortiGate、MikroTik、VyOS、OpenWrt 與 DrayTek 都有；埠寫成別名時，也用別名的內容判斷哪些公開名稱連得到。
- **Cloudflare token 的建立說明改成一步一步**（使用者：不夠清楚）：照 Cloudflare 目前的畫面寫，Zone 與 Account 的權限分開列，並附上直接開啟那一頁的連結。

### 修正
- **OPNsense 的 NAT 規則少了對外位址，對外埠也可能記錯**：新版 API 的欄位名稱不同，對外位址沒有存下來；對外埠與內部埠不同時（例如 18006 轉到 8006），對外埠記成內部埠；1:1 NAT 沒有對到內部主機。同一個介面有兩個公網位址時，公開 DNS 的名稱因此會列到不相干的主機上。升級後下一輪防火牆同步會自動改正。
- **nginx 1.25.1 以上每次檢查設定都警告 `listen ... http2` 已棄用**（客戶截圖）：無害，但看起來像設定壞了。安裝與升級現在會依主機上的 nginx 版本選寫法：認得 `http2 on;` 的用新寫法，舊版維持原樣；改寫前會備份，nginx 不接受就換回來。

## [1.0.31] - 2026-12-24

### 新增
- **Cloudflare 整合（公開 DNS，Beta；唯讀）**（使用者：拉取外部 DNS；migration 0262）。在「管理 → 外部系統整合 → DNS」新增一台，類型選 Cloudflare，貼上 API token 就好（只需要「Zone / Zone / Read」與「Zone / DNS / Read」）。jt-ipam 只讀取，不修改 Cloudflare 的任何設定：
  - **DNS 記錄頁** 列出公開紀錄（A、AAAA、CNAME、MX、NS、SRV、TXT、CAA）、備註，以及有沒有 **經過代理**（橘色雲朵）。公開紀錄不跟 IPAM 比一致性、不當成主機名稱，也不能跟內部 DNS 放在同一個比對群組。
  - **對外開放服務** 每個開口標出哪些公開名稱連得到它：公開名稱 → 防火牆的公網位址 → NAT → 內部主機。防火牆有好幾個公網位址時依介面對應，分不出來就標「可能」；經過代理的名稱只算 Cloudflare 會轉送的連接埠。
  - **FQDN 頁籤** 列出每個公開名稱的對外方式（直接、經過 Cloudflare 代理、指到外部服務）、來源站與外部 DNS 狀態；沒有設定對外網域也會自動查公開 DNS 上的名稱，經過代理的不再誤判成「不是我方」。
  - **異常偵測：公開 DNS 設定**（新類別，可以通知）：公開名稱指到內部位址、來源站位址被沒有經過代理的名稱洩漏、CNAME 指到已經查不到的服務、收信的網域缺少 SPF 或 DMARC、SPF 放行所有人。
  - **IP 變更評估** 列出改址後要到 Cloudflare 修改的紀錄與來源站，以及經過 NAT、改完要從外面驗證的公開名稱。
  - **網域管理** 可以「從公開 DNS 帶入」還沒建檔的網域；IP 詳細資料與 AI 回答也會帶出網際網路上的名稱。
- **Cloudflare Tunnel（Beta；唯讀）**（使用者：也要 CF Tunnel，並搭配拓樸圖；migration 0263）。cloudflared 從裡面主動連到 Cloudflare，防火牆上沒有對應的開口，只看 NAT 與規則看不到這些服務。同一個 token 多給「Account / Cloudflare Tunnel / Read」就會一起讀進來，不給也不影響公開 DNS：
  - **「Cloudflare Tunnel」頁籤**（對外開放服務頁）：每條 Tunnel 的狀態、發布了哪些服務、各自送到哪台內部主機、連線中的 cloudflared 與版本、WARP 用的私有網路路由。cloudflared 跑在哪台由連線位址或名稱推出，推不出來可以由管理員指定（只存在 jt-ipam）。
  - **對外開放服務與連入路徑** 把經過 Tunnel 發布的服務也算成對外開放：公開名稱 → Cloudflare → cloudflared 所在主機 → 內部服務。
  - **拓樸圖** 可以勾選「Cloudflare Tunnel」圖層，看得到 Cloudflare、cloudflared 所在主機、它送到的內部主機與路由過去的子網路；預設不勾，沒有 Tunnel 的站台不會出現這個選項。
  - **異常偵測**（公開 DNS 設定類別）：名稱指到已經不存在的 Tunnel、指到的 Tunnel 沒有對應的服務、Tunnel 沒有任何 cloudflared 連線、有 cloudflared 從不認得的公網位址連線（Tunnel 金鑰可能外流）、cloudflared 版本太舊。
  - **通知**：新事件「Cloudflare Tunnel 中斷 / 恢復」，連續兩次讀到中斷才通知，cloudflared 所在主機在維護期間不通知。
  - **IP 變更評估** 列出要到 Tunnel 修改的服務位址與路由；評估的主機就是 cloudflared 所在主機時，列出會跟著中斷的公開名稱。
- **Cloudflare 的登入保護、加密憑證與 DNS 異動（Beta；唯讀）**（使用者：其他實用的整合；migration 0264）。三項都是選用的權限，少哪一項就只少那一項，畫面與「測試連線」會寫明要補什麼：
  - **登入（Cloudflare Access）**（Account / Access: Apps and Policies / Read）：每個公開名稱與 Tunnel 服務標出外面的人要不要先登入，包括設定了卻擋不到的情況（政策略過所有人、允許任何人、名稱沒有經過代理）。讀不到就寫「讀不到」，不會說成「不用登入」。
  - **「加密與憑證」頁籤**（Zone / Zone Settings / Read、Zone / SSL and Certificates / Read）：每個網域到來源站有沒有加密、最低 TLS 版本、憑證什麼時候到期、哪些名稱沒有憑證涵蓋。
  - **「DNS 異動」頁籤**：每次同步跟上次比對，列出哪個公開名稱新增、移除或改指到別處，保留 90 天，可以搜尋、排序與匯出。新事件「公開 DNS 有異動」可以通知；申請憑證用的驗證紀錄與一直在變的動態 DNS 只記錄、不通知。
  - **異常偵測**（公開 DNS 設定類別）新增九種：遠端管理服務經 Tunnel 發布卻不用登入、Access 略過登入、Access 允許所有人、有 Access 但名稱沒有經過代理、網域的加密模式是關閉、到來源站是明文、憑證 14 天內到期且沒有接替、名稱沒有憑證、防火牆讓所有來源直接連到來源站（可以繞過 Cloudflare）。
  - **對外路徑、AI 分診與 AI 對話** 也會帶出登入狀態；AI 對話可以回答憑證到期日與最近的公開 DNS 異動。
- **支援 OCS Inventory 3.x**（客戶：裝了 OCS 3.1.0 之後整合只得到「404 Not Found」；已在真的 3.1.0 上驗證）。OCS 3.x 是重寫的版本，沒有 `/ocsapi/v1`，所以整合多了 **OCS 版本** 欄位（migration 0260；既有的整合維持 2.x）：
  - **3.x** 用 OCS 帳號讀後端 API（預設在連接埠 8081，不是網頁介面）；帳號只加入內建的「user」群組（唯讀）就夠。3.x 代理與回報到 legacy 端點的 2.x 代理都對得到 IP，欄位跟以前一樣（主機名稱、作業系統、序號、型號、CPU、記憶體、磁碟、資產標籤）。
  - **「測試連線」與同步錯誤** 會講明哪裡不對：對方是 3.x 但整合設成 2.x（或反過來）、網址填成網頁介面而不是後端 API、帳號沒有讀取某項資料的權限、範本沒有網卡區段、帳號密碼走沒有加密的 http。
  - **多套 OCS**：盤點資料現在記著是哪一套寫的，兩套 OCS 的電腦編號相同時，連結與清除不會再互相混到；刪除整合會清掉它寫入的盤點資料。
  - 選填「網頁介面網址」後，裝置頁的「在 OCS 檢視」會開到 3.x 的資產頁。

### 變更
- **GeoIP 只查伺服器上的資料庫**（使用者要求）。以前填了 MaxMind 帳號、還沒下載資料庫的站台，每次查詢都會把 IP 送到 MaxMind 的 web service；這個查詢方式已經移除：
  - MaxMind 帳號只用來下載資料庫，查詢的 IP 不會送出去。
  - **升級後**：填了帳號但從來沒有下載過資料庫的站台，要由管理員到「管理 → 系統設定 → GeoIP（MaxMind）」按「立即更新」（或開啟自動更新），才查得到結果；工具頁會這樣提示。
  - 只用付費 GeoIP2-ISP 資料庫的站台，現在會從該檔查出 ASN。
- **LLM 供應商選錯時直接說要改什麼**：供應商設成 Ollama、對方卻是 LiteLLM 或 vLLM（或反過來）時，以前每個功能只得到「404」。
  現在 AI 對話、判讀、模型清單、「檢查維度」與「思考檢查」都會說出對方是哪一種、要把「LLM 供應商」改成哪個選項。API 金鑰不會送給另一種 API 的探測。
- **嵌入模型輸出太長時，會請它直接輸出 768 維**（OpenAI 相容端點）：Qwen3-Embedding 這類支援縮短的模型不必換掉就能用語意搜尋；
  「檢查維度」會註明有要求縮短。本來就輸出 768 維的模型，送出的請求不變。
- **拓樸圖：同一對路由器之間的多條 VPN 併成一條線，點開列出每一條**（客戶：分店到總部有主線和備援兩條）。以前只取先讀到的那條、其餘丟掉，主線斷了整條看起來就是離線。現在只要有一條在線，這條線就是使用中；兩條以上時線上顯示類型加「×2」；缺的端點位址由另一端補上；面板列出每一筆通道設定的遠端名稱與狀態，點下去開到該 VPN。AI 的拓樸工具也帶上通道數。

### 修正
- **DrayTek Vigor：在 jt-ipam 沒有裝置的路由器，VPN 一條都配不起來**（客戶：新加的分店與總部路由器全都沒配對）：通道兩端都要有路由器的裝置，整合原本只會找、不會建。現在同步時先用管理位址的 IP 記錄連到的裝置、或同名的裝置，都沒有就自動建一台路由器（廠牌 DrayTek、型號序號取自 `sys version`），並把管理位址的 IP 記錄連過去。既有裝置只補空著的欄位。
- **LibreNMS 26.11 以後：FDB 的 VLAN 全部變成空值**（GitHub issue #65）：LibreNMS 把 FDB 的 `vlan_id`（內部 row id）換成 `vlan`（dot1q VLAN 號），jt-ipam 只讀 `vlan_id`，於是每組 MAC＋連接埠都多一筆沒有 VLAN 的記錄，原本有 VLAN 的則不再更新；VLAN 的 MAC 數、拓樸與需要 VLAN 的異常偵測看到的資料越來越少。現在直接讀新欄位（舊版 LibreNMS 照舊經 VLAN 表換算），同一組 MAC＋連接埠帶著 VLAN 回來時，留下的空 VLAN 記錄會一併清掉。
- **站對站 VPN：兩端也用網段配對**（客戶，兩台 Vigor 2962）：撥入端從路由器讀不到對方位址（見下面亂掉的位址），只有一邊找得到另一邊。現在一條通道的本端與遠端網段，剛好等於另一條的遠端與本端網段，就配成同一條（「網段比對」，best-effort；migration 0259 存下網段）。只補公鑰或端點位址配不起來的，略過 0.0.0.0/0，有不只一條符合就不配。VPN 詳細頁顯示兩端網段，配對方式也改成文字說明。
- **DrayTek Vigor：卡在金鑰交換的 SSH 改用 Diffie-Hellman group 1 優先重試**（使用者回報：有些 Vigor 韌體用新版 PuTTY 連會黑畫面，要把 group 1 移到清單最上面）。登入或「取得主機金鑰」逾時時，jt-ipam 會用 group 1 優先再試一次，並記住每台成功的順序；用預設順序就正常的路由器維持原樣，不會被降到較弱的 group 1。帳密錯誤與主機金鑰改變不重試。畫面等主機金鑰最多 75 秒。
- **DrayTek Vigor：亂掉的對端位址被原樣存下來**（客戶，Vigor 2962）：CLI 把某個撥入設定檔的遠端閘道 198.51.100.221 印成 `198.51.100.2200000000000000000`，VPN 頁面就照著顯示。現在對端只收合法的 IP 或主機名稱，其他的留空（也不拿去配對）、不去猜，因為砍掉後面的 0 會得到錯的 .220。撥出的伺服器欄位也一樣檢查。
- **站對站 VPN 配對：路由器的每個 WAN 位址都算數**（客戶問：站對站 VPN 兩端的 Vigor 都加進來，認得出是同一條嗎？）認得出來：一條通道的對端位址是另一台路由器的已知位址就會配對，DrayTek 撥入設定檔的對端從 1.0.30 起就是它接受的遠端閘道。現在 Vigor 的已知位址包含每個 WAN 的位址，不只第一個在線的，所以走 WAN2 的 VPN 也配得起來。
- **OCS 頁：很長的錯誤訊息不換行、超出表格**（客戶截圖）：最後錯誤欄的長網址現在會換行，名稱、網址、錯誤三欄也保留好讀的寬度。
- **OCS 同步紀錄把同一張網卡算成兩筆**：網卡的 IPv4 與 IPv6 是兩列，`matched_ips`（最近一次同步的耗用與日誌）因此多算。現在算的是對到的 IP 記錄數。
- **「新出現的對外開放服務」從來沒有報過任何東西**：偵測讀錯欄位，基準一直是空的。現在會通知並在清單上列 24 小時；升級後第一次執行只重建基準，不會把既有的服務當成新增。
- **DNS 伺服器上刪掉的 zone 一直留著**：以前只處理讀得到的 zone，刪掉的 zone 與它的紀錄永遠留在 jt-ipam，繼續影響主機名稱、異常偵測與比對群組。現在同步時會一起移除；伺服器突然回報「沒有任何 zone」時不刪，並在同步結果講明。
- **比對群組勾選 CAA 之後，整台 DNS 拉取失敗**：資料庫的類型條件漏了 CAA（migration 0262）。
- **編輯 BIND9 的 DNS 服務後，區域清單被清空**：現在表單會帶入原本的區域。
- **戰情室的異常類別「DNS 比對」沒有名稱**：補上顯示文字。
- **LLM 設定頁的模型清單錯誤只顯示前 80 個字**：後半段正好是該怎麼處理。現在完整顯示在欄位上方。
- **重啟後端常常等 20 秒後被強制結束**：開著的主控台、AI 對話與代理的長輪詢不會自己結束。現在最多等 10 秒就收尾，稽核紀錄與連線能正常關閉。
- **只載入部分模型時，OCS 盤點資料的外鍵找不到 OCS 的資料表**：模型登記表補上 OCS，並加守門測試。

### 安全性
- **OIDC 登入換權杖的請求內容正確編碼**：每個欄位都依規範編碼，外部傳入的值不會影響其他欄位。Client Secret 含 `&`、`+`、`%` 這類字元時也能正常登入。安全公告：[GHSA-p93j-35qm-2r5j](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-p93j-35qm-2r5j)。由 Ugur Celik（ucsurf）回報。
- 前端 `axios` 升到 1.22（GHSA-6746-99mh-37fc 高：物件原型被汙染時，fetch 的取消清理會丟出沒有接住的例外）；建置工具 `postcss-selector-parser` 升到 7.1.8 以上（GHSA-67xj-gfww-g738 中，不在出貨的檔案裡）。

## [1.0.30] - 2026-12-17

### 新增
- **拓樸版面可以儲存，個人與全站都有**（客戶需求：「拉好的版面可以存並設預設，才不用每次打開都要重新排」；migration 0258）：
  - 拓樸頁新增 **版面** 選單，存下每個節點目前的位置，依檢視方式（只看子網路、存取層、交換器中心、自動）分開存。位置是一個節點一筆，換子網路篩選時，同一個節點仍在同一個位置。
  - **預設**：每個人都可以把一個版面設為自己的預設；管理員另外可以存全站版面（大家看得到，只有管理員能改）並設全站預設。開頁面時先用自己的預設，沒有才用全站預設，都沒有就自動排版。
  - **新節點**：版面存好之後才出現的節點，排在它連到的節點旁邊；已不存在的節點直接忽略。
  - 同一個選單可以覆寫、刪除（以它為預設的一起清掉）、改回自動排版；每個變更都留稽核；系統匯出 / 匯入時跟著帳號一起搬。
- **在網頁上更換本站 SSL 憑證，失敗自動換回**（直接模式，也就是 uvicorn 自己提供 HTTPS）。系統設定 › 本站 SSL 憑證顯示使用中的憑證；**更換憑證** 可以上傳 PEM 憑證加私鑰（有密碼的私鑰也可以）、PFX，或從「憑證管理」選一張，先檢查、不動到使用中的憑證：
  - **擋下**：私鑰不成對、已過期或還沒生效、RSA 小於 2048、瀏覽器不接受的金鑰類型。
  - **警告**：憑證不含這台的網址主機、憑證鏈接不到根憑證（缺的中繼憑證會盡量從系統信任庫補上）、自簽、30 天內到期。
  - **套用**：由一個以 root 執行的小程式（`jt-ipam-tls-apply`，systemd 路徑單元觸發；後端本身不能寫憑證檔、也不能重啟自己）備份舊檔、換上新檔、重新啟動服務，再實際連線確認送出的是新憑證，任何一步失敗立刻換回。
  - **確認**：之後管理員有 2 到 15 分鐘按 **確認保留**；沒有確認（例如瀏覽器不信任新憑證、頁面連不上）會自動換回，中途重開機也一樣，不會把自己鎖在外面。之後要退回可以按 **還原上一張憑證**，舊憑證保留 5 份。
  - 代理會靠身分金鑰自動跟上新憑證；每一步都留稽核。
  - **nginx 模式不更動**：卡片會說明憑證屬於 nginx 的設定，引導改用憑證派送（在主機上裝派送代理，設定檔選 nginx）。
  - 安裝與升級會裝上 `jt-ipam-tls-apply.path` / `.service` 與 `/usr/local/libexec/jt-ipam-tls-apply`，`doctor` 會檢查。

### 修正
- **DrayTek Vigor：32 號以後的 LAN-to-LAN 設定檔從沒讀到，撥入型設定檔的類型也不對**（客戶，Vigor 2952 與 2962）：
  - **全部設定檔**：路由器最多有 200 個設定檔，不是 32 個。現在先讀設定檔總表（`vpn list`），只對用到的設定檔讀細節（一個指令取代 32 個）；讀不到總表時照舊逐一讀 1～32。
  - **撥入型設定檔**：它們的撥出欄位只是沒用到的預設值（撥入設定檔會因此顯示「PPTP」或「IPsec」）。類型與對端改取自撥入設定（`vpn list <n> in`：允許的撥入類型，以及有指定時的允許來源位址）；允許多種類型時類型維持「其他」，並把允許的類型寫進說明。撥入設定裡的使用者名稱、密碼與預先共用金鑰在解析時就丟掉，跟撥出設定一樣。
  - **指令變少，頁面也講清楚**（客戶：轉送到 NAS 的 Vigor 記錄裡每個 SSH 指令都看得到）：每次同步約 10 個指令，加上每個使用中的設定檔 3 個，不再逐一讀 32 個設定檔。DrayTek 頁與文件寫明每次同步都會用 SSH 登入、每個指令都會出現在路由器的系統記錄，以及怎麼過濾。
  - **即時狀態**：4.4.x 韌體的總表會回報每個設定檔是否連著，所以通道只有在連線中才算「使用中」；3.9.x 仍然只表示設定檔是否啟用。
- **拓樸：VPN 遠端站點名稱是「1」「2」「3」，還標「同名 1/2」**（客戶，兩台 Vigor）：沒有對端位址的遠端站點（撥入型的 LAN-to-LAN 設定檔）用通道名稱的最後一段命名，DrayTek 那段就是設定檔編號，兩台的設定檔 1 就撞名了。VPN 通道新增「遠端名稱」（migration 0257，DrayTek 填入設定檔名稱），站點名稱依序用遠端名稱、對端位址、完整通道名稱（含路由器名稱）。站對站 VPN 清單與詳細頁也顯示遠端名稱（在通道名稱下方）。
- **DrayTek Vigor：Port Redirection 的埠號是錯的，兩台路由器的規則也分不出來**（客戶，Vigor 2952 與 2962）：
  - **埠號錯誤**：實機的 `srv nat showall` 把 Port Redirection 的埠號印成位元組顛倒的數字（25 印成 6400、443 印成 47873、8080 印成 36895），很多規則的協定也印成 `---`，所以 NAT 頁與「對外開放服務」顯示錯的埠號和 any。Port Redirection 改從 `srv nat portmap table` 取得（埠號、協定、Service Name），WAN 位址與啟用狀態仍取 `srv nat showall`；Open Ports 與 DMZ 不變（它們的埠號是對的）。讀不到這張表時，Port Redirection 規則保留位址但不帶埠號，NAT 資料集標「部分完成」並附原始輸出，不再顯示錯的數字。
  - **說明帶入 Service Name**：規則的說明改成 Service Name 加上路由器編號，例如 `smtp 142 10.0.0.17 (DrayTek R01)`。
  - 多送一個查詢指令：`srv nat portmap table`（唯讀）。
- **DrayTek Vigor：同步失敗 `duplicate key value violates unique constraint "nat_origin_external_unique"`**（客戶，第三台 Vigor）：一組 Open Ports 可以有好幾個埠，`srv nat showall` 每個埠印一行、用同一個編號（`O01 UDP 53`、`O01 TCP 25`…）。以前每行都存成 `O01`，第二行就撞唯一鍵，整次同步失敗。現在同組第一行沿用原編號，其他行是 `O01#2`、`O01#3`（既有資料不重建）。埠號全是 0 的是空的設定格，沒有開放任何東西，直接略過，不再撞埠號範圍檢查。
- **對外開放服務：防火牆欄只寫「draytek」，看不出是哪一台**（客戶有一台 Vigor 2952 和一台 2962）：這個清單自己有一份 NAT 來源對照，DrayTek 沒列進去，實例名稱從來沒查到。現在 NAT 頁與對外開放服務共用同一份 NAT 來源對照（`app/services/nat_sources.py`），會寫 NAT 規則的整合沒登記時守門測試會失敗。
- **DrayTek Vigor：實機上的連接埠、LAN 網段顯示「格式未知」**（客戶的 Vigor 2952 / 2962）：`port status` 是每埠一行的格式，而且有兩種（4.4.x 是 `% port 2-SFP : link DOWN, speed= ---- bps, duplex= ----`，3.9.x 是 `% port 1 : link UP , speed= 1000 Mbps, duplex= FULL, FlowControl= ON` 與 `% WAN1 : …`），手冊沒有範例；`show lan` 的表頭是大寫（`Status IP Mask DHCP Start IP Pool Gateway`），手冊範例是小寫。兩者都能解析了，LAN 網段與 DHCP 發放範圍會重新進來。資料集「格式未知」或不完整時，現在會留下路由器的原始輸出（最多 8,000 字），在 DrayTek 頁點那個標籤就能看到並複製。頁面也寫明已驗證的機種，以及 Linux 系統的機種（Vigor 2960、3900）目前不支援。
- **DrayTek Vigor：金鑰交換一直做不完**（客戶回報，Vigor 2133 / 2952 / 2962 的 DraySSH_2.0）：路由器的 SSH 伺服器收到太長的演算法清單就不回應。jt-ipam 送出約 2.6 KB（光金鑰交換就 34 個：函式庫預設加上舊設備相容的附加項），客戶的 OpenSSH 卻能立刻拿到路由器的清單。DrayTek 改用精簡的明列清單（約 0.4 KB），涵蓋 DraySSH 提供的演算法（diffie-hellman-group1/14-sha1、ssh-rsa / ssh-dss、CTR / CBC、hmac-sha1），另留少數新式演算法給較新的韌體；「取得主機金鑰」與採集都用這份。以「第一個封包太長就不再轉送」的代理擋在行為同 DrayOS 的伺服器前測試。
- **DrayTek Vigor「取得主機金鑰」只顯示「連線失敗，請稍後再試」**（客戶在 1.0.29 回報，Vigor 2952 / 2962）：瀏覽器等 15 秒就放棄，跟伺服器給路由器做金鑰交換的時間一樣長，伺服器的說明（連不到、金鑰交換逾時）根本送不到畫面。現在給路由器 30 秒、畫面等 60 秒。沒有說明的錯誤也會講清楚：逾時就說逾時，伺服器錯誤帶出 HTTP 狀態碼，不再一律說「連線失敗」。

## [1.0.29] - 2026-12-14

### 新增
- **原碼掃描範圍**，供第三方原碼檢測（SAST）設定：`SECURITY.md`（含繁中、日文版）列出不算產品原碼的路徑（測試碼、測試靶與安裝關卡、內附的 guacamole-common-js、說明網站、開發與發版工具、鎖定檔），以及一律要掃的範圍（後端、資料庫遷移、前端、代理、部署、安裝 / 升級腳本、CI 工作流程）。同一份清單也設定在 SonarQube（`sonar-project.properties`，測試碼標為 tests）、Semgrep（`.semgrepignore`）、Snyk Code（`.snyk`）、Bandit（`[tool.bandit]`，改為只排除測試：遷移會在客戶的資料庫上執行）與 GitHub linguist（`.gitattributes`）；`backend/tests/test_scan_exclusions.py` 會在各處不一致、排除的路徑已不存在，或產品原碼被排除時失敗。

### 變更
- **拿掉 Beta 標示**：VMware ESXi / vCenter、Microsoft Hyper-V / SCVMM、Windows DHCP Server、ISOinsight。設定頁的 Beta 標記與「尚未在實機驗證」提示、README 與說明網站上的 Beta 字樣都已移除。

### 安全性
- **SMTP「不加密」從不升級成 TLS**（內部原始碼掃描：Insecure Transport: Mail Transmission）。選項改成「不強制加密」：伺服器有提供 STARTTLS 時照樣加密，用同一套憑證設定驗證（這個模式也會顯示「驗證伺服器憑證」與 CA 欄位）；沒有提供時只寄信不登入，有填帳號密碼就拒絕寄出並回代碼 `smtp_plaintext_auth_refused`，帳密不會以明文送出。用 STARTTLS 或 SSL/TLS 的站台不受影響。**升級注意**：原本選「不加密」、轉信主機有 STARTTLS 但用自簽憑證的站台，會改成回 `smtp_cert_verify_failed`，請貼上它的憑證或關閉驗證；轉信主機沒有 STARTTLS 卻有填帳號的站台會被新的檢查擋下，請清空帳號或改用 STARTTLS。
- **Docker 映像不再安裝任何系統套件**（內部原始碼掃描：Dockerfile Misconfiguration: Dependency Confusion）：後端階段拿掉 `apt-get install`（Python 依賴都有預編 wheel，改用 `pip install --only-binary=:all:`；entrypoint 改用 asyncpg 等 PostgreSQL，不再用 `pg_isready`）；web 階段改用 Debian 版 `nginx:stable`，它本來就有第一次啟動產生自簽憑證用的 openssl，不再用 `nginx:alpine` 加 `apk add openssl`。

### 修正
- **DrayTek Vigor：「取得主機金鑰」每台都失敗**（客戶回報：Vigor 2135、2952、2962，最新韌體）：DrayOS 提供的主機金鑰是 DSA（`ssh-dss`），金鑰交換是 `diffie-hellman-group1/14-sha1`。取得主機金鑰時把相容演算法只放在連線選項裡，而 `asyncssh.get_server_host_key` 會用自己的預設值蓋掉選項裡的金鑰交換與主機金鑰演算法，舊演算法從來沒送出去（「Unable to find compatible server host key」）；相容清單也少了 `ssh-dss`。兩者都修正，SSH 主控台比對主機金鑰時同樣的覆蓋（金鑰交換那一半）也一併修正。以行為同 DrayOS 的 SSH 伺服器測試（只有 DSA 主機金鑰、group1 / group14-sha1、CBC）：取得主機金鑰成功，釘選後登入並執行指令成功。連接埠請填路由器的 SSH 埠（預設 22），不是網頁管理埠。
- **編輯帳號的密碼欄寫「密碼 (≥ 12 字元) (選填)」**（客戶回報）：改為「新密碼（要變更才填，至少 12 字元）」，填了未滿 12 字元會在儲存前擋下，跟新增帳號一致。
- **NAT 頁依「來源 IP」「目的 IP」「裝置」排序時順序是亂的**（GitHub issue #64）：這幾欄以 IP / 裝置的 id 當欄位鍵，排序比的是 id（UUID），不是畫面上的 IP 或裝置名稱。現在欄位可以指定排序依據，NAT 這三欄改依 IP 位址（數值）與裝置名稱排序。同樣問題一併修正另外 19 個「存 id、顯示名稱」的欄位：進階設定的租戶 / 聯絡人群組、電路業者、類型與裝置，實體設施的地點、配線面板、機櫃與電源迴路，虛擬化的叢集，防火牆，IP 申請的子網路，以及 Zabbix、Checkmk、DrayTek、DNS 記錄的「已連結 / 有 IP」欄。另加守門測試：新增以 id 為鍵、顯示別的內容卻沒指定排序依據的欄位時會失敗。
- **對外 HTTPS 連線改為信任作業系統的憑證庫**（客戶回報：nginx 後面的 LiteLLM 用內部 CA 的憑證，jt-doc-tools 用同一個網址抓得到模型，jt-ipam 卻是 CERTIFICATE_VERIFY_FAILED）。原本驗證憑證只用 Python 套件內建的 CA 清單，用 `update-ca-certificates` / `update-ca-trust` 裝進系統的內部 CA 一律不認。現在用系統憑證庫加上原本的內建清單（原本驗得過的照樣驗得過），LLM 伺服器與所有勾選「驗證 TLS」的整合都適用；系統新加的 CA 5 分鐘內生效，不用重啟。新增疑難排解條目。

## [1.0.28] - 2026-12-07

### 新增
- **交換器每個連接埠的 VLAN 設定**（migration 0256）。裝置連接埠多了 VLAN 模式（access / trunk）、PVID 與 untagged / tagged VLAN，唯讀：
  - **資料來源**：SNMP 收集（掃描代理 1.24.0，跟「介面」一起讀：Q-BRIDGE-MIB，或傳統 Cisco IOS 的 VLAN 成員與 VTP trunk 表）、MikroTik（bridge 埠的 PVID 與 bridge VLAN 表）、LibreNMS（只有 PVID，不會蓋過完整成員）。代理會自己更新到 1.24.0。
  - **裝置詳細資料 › 連接埠 / 佈線**：新增 VLAN 欄（連續的 VLAN 縮成範圍，滑過看完整清單與來源），匯出也有。
  - **VLAN 頁**：「設定的埠」數量，放在 MAC 表的數量旁邊（後者改稱「觀察到的埠」）；成員對話框列出設定上有這個 VLAN 的交換器埠（untagged、tagged 或 PVID）。
  - **IP 詳細資料**：交換器位置顯示主機所接埠的 VLAN 設定；那個埠沒有子網路登記的 VLAN 時提醒。
  - **IP 變更評估**：把位址改到另一個 VLAN 的子網路時，提醒主機接的交換器埠也要一起改。

### 修正
- **Redis 起不來：Failed to configure LOCALE for invalid locale name**（同一位客戶，Ubuntu 26.04）：主機的預設語系指向沒有產生的語系（只產生 `zh_TW.UTF-8`、`LANG` 卻是 `en_US.UTF-8`），Redis 8 啟動時套用系統語系失敗就結束，從 SSH 手動啟動反而正常。安裝與升級現在給 Redis / Valkey 服務一份 systemd drop-in，固定用 C 語系（jt-ipam 用不到 Redis 的語系排序）；升級時只有新放上去、而且 Redis 沒在跑才重啟。Redis 起不來時，安裝畫面印出佔用埠的程式、Redis 自己的日誌（Debian / Ubuntu 寫在 `/var/log/redis/redis-server.log`，journal 裡看不到）與一次前景啟動的結果。疑難排解頁新增一則。
- **安裝在「Configuring Redis」停住：redis-server.service failed**（客戶回報，Ubuntu 26.04，PostgreSQL 修好之後的下一步）：安裝把 Redis 設成 `bind 127.0.0.1 ::1`，主機沒有 IPv6 時綁不上 `::1`，Redis 就拒絕啟動。改成 `bind 127.0.0.1 -::1`（沒有 IPv6 就略過；Redis 6.0.9 起與 Valkey 都支援，實測 EL9 的 6.2 與 Ubuntu 26.04 的 8.0）；Redis 起不來時直接印出它的日誌。開機參數完全停用 IPv6 的主機，nginx 站台設定也拿掉 `listen [::]`，不然下一步換 nginx 起不來。疑難排解頁新增一則。
- **安裝在「Configuring PostgreSQL」停住：`.s.PGSQL.5432` No such file or directory**（客戶回報，Ubuntu 26.04，之前也有客戶遇過）：Debian / Ubuntu 的 `postgresql` 服務只是空殼，啟動成功不代表有叢集在跑；套件安裝時沒建立叢集、叢集停著，或 5432 被別的版本佔著時，下一步 psql 就找不到 socket。安裝現在會確認叢集真的在 5432 接受連線：沒有叢集就用 C.UTF-8 建立、停著就啟動並等它就緒（最多 60 秒），被分到別的埠時直接指出是哪個叢集佔著 5432，仍不行就印出叢集清單與日誌。`doctor` 對連不到資料庫的建議也改成看叢集本身（`pg_lsclusters`、`postgresql@*`），不再是會顯示正常的 `systemctl status postgresql`。疑難排解頁新增一則。
- **可用性長條的格子在縮放時「合併」**（客戶回報，1920×1080 在 100% 與以下的縮放）：每格原本用 flex 等分加 1px 間隔，寬度不是整數、縮放後 1px 又不到一個實體像素，部分間隔被四捨五入成 0，兩格就黏在一起。改成依容器寬度與像素比，在實體像素上分配每格寬度與間隔（每個間隔至少 1 個實體像素），用 SVG 畫。儀表板「可用性追蹤」與 IP / 裝置詳細頁的「可用性」都適用；縮放改變時自動重算。

### 安全性
- 前端 `vue-i18n` 升到 11.4.25（GHSA-9qc3-h48f-7h96 高：sanitizeTranslatedHtml 可被繞過；GHSA-786j-gfwp-vhm5 中：escapeParameter 漏掉元素）。jt-ipam 沒有開啟這兩個選項（少數帶 HTML 的翻譯是寫死的說明文字，不含使用者輸入），但這個套件在提供給瀏覽器的網頁裡，一律升版。

## [1.0.27] - 2026-12-03

### 新增
- **DrayTek Vigor 整合**（Beta，唯讀），在 管理 > 外部系統整合 > DrayTek Vigor。**依原廠 CLI 手冊與 VigorACS REST 文件實作，尚未實機驗證，不代表任何型號已通過認證。**
  - **SSH 讀路由器**：只送常數清單裡的查詢指令（`sys version`、`port status`、`vlan status`、`show lan`、`ip arp status`、`srv dhcp status`、`srv nat showall`、`wan status`、`vpn list 1～32 com / out / net`）。讀型號韌體、連接埠、VLAN（只有成員埠）、LAN 網段與 DHCP 發放範圍、租約、ARP、NAT（Port Redirection / Open Ports / DMZ，進共用的 NAT 頁）與 WAN。
  - **站對站 VPN**：LAN-to-LAN 設定檔建成 VPN 通道，跟 OPNsense 一樣列在 VPN 通道頁、畫在 IP 拓樸圖，兩端都在 jt-ipam 時自動配對。狀態代表設定檔是否啟用，不是即時連線狀態。設定檔裡的密碼與預先共用金鑰不會儲存。
  - **SSH 防護**：帳號不一定唯讀，新增、換帳號 / 密碼 / 位址、重新啟用時，管理員要確認警語（記錄誰、何時、哪一版）。主機金鑰取得後由管理員核對指紋才釘選，之後金鑰改變就停止採集；帳密錯誤後排程不再自動重試。
  - **逐資料集狀態**：每個資料集回報成功、部分、未提供、權限不足、格式未知、不完整或錯誤。版型認不出來的輸出不寫入，讀取失敗的資料集保留上一次成功的資料。
  - **VigorACS 3**：用 REST API（HTTPS Basic Auth）讀裝置清冊與離線清單；逐台讀型號 / 韌體 / WAN 位址是選用的，預設關閉（要系統管理員帳號）。「不在離線清單」照實顯示，不會當成在線。裝置先以序號、再以唯一名稱對應到 jt-ipam 的裝置。
- **FortiGate SD-WAN**（Beta，唯讀；依 Fortinet 文件實作、尚未實機驗證）。預設開啟（`sync_sdwan`），升級後既有的 FortiGate 自動開始讀；沒開 SD-WAN 的裝置就是零筆。
  - **讀取內容**：成員（介面、區域、閘道、優先序 / 成本）、效能 SLA 的設定與各成員的狀態（延遲、抖動、遺失率、是否符合 SLA，ADVPN 捷徑各自一列）、SD-WAN 規則。以 VDOM 為單位、只發 GET；FortiOS 6.2 自動改讀 `virtual-wan-link`。
  - **在哪裡看**：FortiGate 防火牆檢視頁新增 SD-WAN 頁籤；FortiGate 設定多了「SD-WAN（Beta）」選項。測試連線改為檢查 12 支端點。
  - **IP 變更評估**：列出以這個位址為 SD-WAN 成員下一跳閘道（嚴重）、來源位址，以及效能 SLA 探測目標（高）的設定。
  - **讀取失敗**：設定讀不到就保留上一次的資料；只有狀態讀不到時設定照樣更新、保留上一次的 SLA 狀態。

### 安全性
- Python 套件下限：`authlib` 1.9.1、`dnspython` 2.9.2、`pyasn1` 0.6.5（ldap3 帶進來的）、`joserfc` 1.7.6（authlib 帶進來的）、`opentelemetry-api` 1.45.2（mcp 帶進來的），開發用的 `filelock` 4.2.1、`msgpack` 1.2.3。都是 2026-12-02 pip-audit 新出現的公告；寫下限讓既有站台升級時換掉。

## [1.0.26] - 2026-12-02

### 新增
- **可以安裝在 RHEL / Rocky Linux / AlmaLinux 9、10**（x86_64）。`jt-ipam.sh install` 與 `upgrade` 的指令與 Debian / Ubuntu 相同：
  - **套件**：用 dnf，並開啟 EPEL 取得 guacd 的兩個函式庫（`libvncserver`、`libssh2`），不需要 CRB。PostgreSQL 16 用發行版自己的（EL9 是 `postgresql:16` 模組串流）與它的 `pgvector`，Redis 改用 Valkey 8（RHEL 10 已經沒有 Redis），Python 3.12 與 Node.js 22 也用發行版的（NodeSource 的 RPM 套件庫只當備援）。
  - **PostgreSQL**：會建立資料庫叢集，並把 `pg_hba.conf` 裡 127.0.0.1 / ::1 的兩行 `ident` 改成 `scram-sha-256`，後端用密碼登入才連得上（原檔留一份 `pg_hba.conf.pre-jt-ipam`）。
  - **SELinux 維持 enforcing**：安裝腳本打開 `httpd_can_network_connect`、把建置好的網頁標成 `httpd_sys_content_t`（每次建置前端後重標），並把 8088 埠加進 `http_port_t`。少了布林值或標籤時 `doctor` 會說，並給修正指令。
  - **firewalld**：有在跑時開放 HTTPS 與 HTTP（direct TLS 模式開後端的埠）。
  - **nginx**：建立 `sites-available` / `sites-enabled` 目錄並由 `conf.d` 引入，站台設定檔在各系統的路徑都一樣，升級時的 nginx 修補照常適用。
  - **guacd** 有 `el9`、`el10` 兩份預編檔（同一個主版號的 RHEL、Rocky Linux、AlmaLinux 共用），實際連 RDP、VNC、SSH 驗證過。EL10 那份在 x86-64-v2 的 CPU 上也能跑（AlmaLinux 的 v2 版）。
  - RHEL 系無法使用的：選用的 FreeRDP 主控台引擎（需要 ffmpeg，這些系統沒有提供）；RDP 用預設引擎 guacd。
  - 提示裡的套件名稱（版本資訊頁的選用工具、PDF 缺字型）在這些系統上顯示 dnf 的套件名稱。
- **RHEL / Rocky Linux / AlmaLinux 的內網（離線）安裝**（Docker Compose 路徑）。`offline-export.sh --rhel 9`（或 `--rhel 10`）會另外打包 Docker CE 套件（已用 Docker 的金鑰驗過簽章）與 `INSTALL.txt`，給連不到 download.docker.com 的主機用。沒有 Docker 時腳本改用 Podman，憑證資料夾掛載時加上 SELinux 標籤（`:z`），base 映像改寫完整名稱，Podman 才不會問要用哪個 registry。

### 變更
- guacd 在所有作業系統都換成 build 5（原始碼與修補不變，這次多編了 RHEL 系）：升級時會重裝一次。

### 安全性
- 前端建置工具：`cross-spawn` 升到 7.1（GHSA-ghv9-86vm-4v8m，只影響 Windows 上執行批次檔）、`glob` 升到 14.0.6 以上（GHSA-qxr8-q827-836c）、`minimatch` 升到 11.0.8 以上（GHSA-cf2h-pxjq-68xw、GHSA-c859-jr93-m5j4、GHSA-hqmv-qgp3-jx75）、`ws` 升到 8.23（GHSA-37g9-w4hg-h9qr，測試工具用的），用 pnpm overrides。兩者都不在提供給瀏覽器的網頁裡。

### 修正
- **RHEL 系主機上的掃描代理裝得到全部探測工具**：那邊的 `nmblookup` 在 `samba-client`（安裝程式原本要的 `samba-common-tools` 沒有它），mDNS 也跟 Debian 一樣裝 `avahi-tools`（`JT_IPAM_NO_MDNS=1` 可略過）。

## [1.0.25] - 2026-11-30

### 新增
- **憑證推送到 NetScaler ADC / WAF**（Beta）。NetScaler WAF 是 ADC 上的功能，一個目標兩個都涵蓋；走 NITRO API（13.1、14.1），帳密是 NITRO 帳號與密碼：
  - 替換一張 certkey 的內容，綁定它的虛擬伺服器不用重綁；輸入新的名稱會建立一張。「讀取設備上的憑證」列出 certkey 的 CN、簽發者、到期日，以及有沒有綁在虛擬伺服器上。
  - 中繼憑證會上傳並連結（NetScaler 更新憑證時會解掉原本的 CA 連結，所以每次都重連）；有 HA 對端時先把憑證檔同步過去。
  - 推完會儲存設定；設備上本來就有別人未儲存的變更時不存（會一起寫進開機設定），改成警示請管理員自己存。
  - 連到綁定這張 certkey 的虛擬伺服器確認（VIP 在 NAT 後面時可以填確認位址），對方不是出示新憑證就換回原本的。中繼憑證不是這張憑證的簽發者時，NetScaler 會拒絕連結，也會換回。
  - 已在 NetScaler CPX 13.1 與 14.1 實測（`scripts/netscaler-test-target`）。
- **清單的「欄位」選單列出自訂欄位**（GitHub issue #62）：子網路、IP、裝置清單（以及子網路頁的 IP 表）的「欄位」選單會列出已定義的自訂欄位，勾了就顯示在表格裡，跟內建欄位一樣能拖拉排序、還原預設（預設不顯示）。值以文字呈現（是 / 否顯示 ✓ / ✗、複選以逗號連接）。子網路與裝置清單可以依自訂欄位排序；IP 清單是後端排序，不提供。
- **Sophos Firewall 整合**（Beta，唯讀）。透過 XML API 讀 Sophos Firewall（SFOS v20 以後，舊稱 XG），設定在「管理 > 外部系統整合 > Sophos Firewall」：
  - 讀取防火牆規則（依比對順序）、主機物件（IP Host、IP Host Group、FQDN Host）、有轉換目的地的 NAT 規則、動態 ARP 表與站對站 IPsec 連線。只送 `<Get>`。
  - ARP：鄰居表只有 REACHABLE 算上線證據（`arp:sophos`，升級後自動採信）；STALE 只補 MAC，靜態項目不採用。
  - NAT 規則寫的是主機物件名稱，同步時先換成位址，再連到對外與內部的 IP 記錄。只做來源轉換的 NAT（SNAT、MASQ）不算對外開放。
  - 規則會進 IP 頁的防火牆反查、規則異動偵測與 IP 變更評估；通道畫在 IP 拓樸圖上。
  - 「測試」先登入，再逐項回報能不能讀與筆數。兩個最常見的設定錯誤會直接講怎麼處理：API 沒開（532）、jt-ipam 的位址不在防火牆的允許清單（534）。
  - XML API 沒有金鑰，管理員密碼每次請求都會帶（經 XML 跳脫）；jt-ipam 加密保存，系統匯出也會帶上。
  - 依官方 API 文件與 Sophos 官方 SDK 實作，用模擬伺服器測試；尚未在實機驗證。不讀 DHCP（XML API 讀不到租約），憑證推送到 Sophos 尚未支援。
- **VyOS 與 OpenWrt 整合**（Beta，唯讀），設定在「管理 > 外部系統整合」。兩者都是路由器兼防火牆兼 DHCP 伺服器，所以除了防火牆資料，也會寫進共用的 DHCP 表：
  - **VyOS**：透過 HTTPS REST API（1.3 到 rolling），讀每一個規則集的防火牆規則與群組、目的地 NAT、DHCP 範圍、固定配置與目前的租約、ARP 表、站對站 IPsec 與連線狀態。VyOS 的 API 金鑰沒有權限等級，jt-ipam 只會呼叫 `/retrieve`、`/show`、`/info`（呼叫其他端點測試就會失敗）。
  - **OpenWrt**：透過 LuCI 的 ubus JSON-RPC，讀防火牆規則與 ipset、埠轉發、DHCP 範圍（依介面網段換算）、固定配置與租約、鄰居表。建議用唯讀帳號而不是 root：`deploy/openwrt/jt-ipam.json` 是要裝的 rpcd ACL，帳號少了哪一項權限，「測試」會直接列出來。
  - ARP 只有 REACHABLE 的鄰居算上線證據（`arp:vyos`、`arp:openwrt`，升級後自動採信）；其他狀態只補 MAC。
  - 埠轉發進「對外開放服務」，規則進 IP 頁的防火牆反查、規則異動偵測與 IP 變更評估，未授權 DHCP 偵測也認得這兩種伺服器。
  - 已在真的 VyOS 2026.11 rolling 與 OpenWrt 25.12.6（含唯讀帳號）驗證；`scripts/router-test-targets/run.sh` 可以用容器重建兩台測試靶。
- **IP 頁與裝置頁顯示這台主機的憑證派送**。IP 頁新增「憑證派送」一區、裝置頁新增同名卡片：
  - **裝在這台主機上的派送代理**：對應到這台裝置的代理，或最後從這個位址回報的代理。顯示版本、驗證 jt-ipam 的方式、最後回報時間，以及每張部署的憑證是否最新、剩幾天。代理已對應到別台裝置、只是經 NAT 從這個位址回報的，不會掛到這個位址上。
  - **推憑證到這台的推送目標**：API 位址或確認位址就是這個 IP（或它的主機名稱）的推送目標，附上次推送結果。
  - 代理最後回報的時間也列在「各來源最後出現」（不列入上線判定），點時間會帶到裝置頁的卡片。
  - 代理資訊比照「憑證派送現況」頁（管理員與萬用讀取的唯讀檢視者）；推送目標比照它的清單，只有管理員看得到。
  - IP 變更評估會列出從這個位址回報的派送代理（代理會自己跟上新位址；限制代理來源位址的防火牆規則要一起改）。

### 修正
- 手機上有維護正在進行時，頂端列的「維護中 N」會把帳號按鈕擠出畫面。640px 以下改成跟其他頂列按鈕一樣只顯示圖示與件數，頂端列的留白也收小。
- SNMP 收集裡設備標成 reachable 的 ARP 來源，中文標籤由「ARP 表（SNMP，reachable）」改成「ARP 表（SNMP，可達）」（日文「到達可能」），不再直接顯示英文原文。
- **被授予「單位」物件層級授權的帳號打不開單位頁**（GitHub issue #61）：API 本來就照物件授權過濾，但選單與頁面只讓管理員進。`GET /auth/me` 多回 `visible_types`（看得到的物件類型：全域或至少一筆物件層級授權），選單與頁面照它決定。這種帳號只看得到被授權的單位，有寫入授權就能修改，「新增」按鈕照建立權限反灰。

## [1.0.24] - 2026-11-25

### 安全
- **升級時後端的 Python 相依套件也一起更新。** 以前升級只補裝缺的套件，已經裝著的一直停在當初那一版，包括已公開弱點的版本（跑得久的站台上 Authlib、dnspython、pyasn1 等），而全新安裝與 CI 的稽核拿到的永遠是最新版，看不出來。現在升級會把相依套件都升到相容的最新版，與全新安裝是同一組版本。
- **Email 通知會驗證 SMTP 伺服器憑證**（內部原始碼掃描發現）。以前用 STARTTLS 或 SMTPS 時從來不檢查寄信伺服器的憑證（Python 寄信程式庫預設不驗），中間人拿任何憑證都能接住連線、看到 SMTP 帳號密碼。現在會用系統信任清單驗證憑證與主機名稱。
  - **轉信主機用自簽憑證或企業內部 CA**：到「管理 → 通知發送設定 → Email (SMTP) → CA 憑證」貼上那張憑證。設定後只信任這裡的憑證，主機名稱照樣比對，連線仍防得住中間人。真的拿不到憑證，才關閉「驗證伺服器憑證」（仍然加密，但不再防攔截；畫面上會寫明）。
  - 驗證失敗會明講「SMTP 伺服器憑證驗證失敗」並提示上面兩種做法，不再只是一行 SMTP 錯誤。只是名稱對不上時（最常見：SMTP Host 填 IP，憑證卻是發給主機名稱），訊息會直接列出憑證上的名稱，讓你知道要改填什麼；設定頁的 SMTP Host 填 IP 時也會提醒。
  - 用 `SMTP_*` 環境變數設定的站台：`SMTP_VERIFY_TLS=false` 可關閉驗證。
- **Docker 映像的後端改用非特權帳號執行**（同一次掃描）。後端與同步排程容器以前是 root，現在是 `jtipam`（uid 10001），只擁有 `/var/lib/jt-ipam`，程式碼對它唯讀。systemd 安裝本來就用專用帳號，不受影響。

> **升級注意：** 如果 Email 通知走的轉信主機用自簽憑證，升級後在「通知發送設定」貼上它的憑證（或關閉驗證）之前，寄信會失敗。SMTP Host 填的是 IP、而憑證是發給主機名稱時也一樣，請改填主機名稱。可以用同一頁的「寄出測試」確認。

### 新增
- **佈線自動推斷：證據明確的線系統自己接**（佈線、追線）。每輪同步後，判斷得出兩端各是哪個埠的，就自動接線：
  - **LLDP / CDP 鄰居**（LibreNMS、掃描代理的 SNMP 收集、MikroTik）：對方宣告自己接在哪個埠，兩端的埠都對得到 jt-ipam 的連接埠。
  - **交換器埠只看到一個 MAC**，這個 MAC 只屬於一台裝置、也沒有出現在這台交換器的其他埠。裝置只有 IP 記錄（MAC＋所屬裝置）、沒有網卡埠資料時，會替它建一個網卡埠再接線。
  - **交換器埠只看到一台虛擬化主機和它的 VM。**
  - 橋接、bond、VLAN 介面不當接線端；bond 成員共用 MAC、MAC 屬於兩台裝置或出現在兩個埠、超過 24 小時的舊 MAC 表，一律不猜。
  - **人工優先**：人建的線一律不動。跟人工線不一致的證據、只靠 MAC 表推出的交換器直連、互相矛盾的鄰居宣告，都列成建議，可以接受或忽略；衝突的建議有「接受並取代」，確認後移除那兩個埠上目前的線、改接成建議的這條。改過的自動線變成人工；刪掉的自動線會被記住、不再自動建回（可以復原）。
  - 設備換埠時自動線跟著改；證據只是消失（關機、MAC 表老化）先留 14 天才撤掉。
  - 佈線清單多了「來源」欄與篩選（自動的線會顯示依據與最後確認時間），追線路徑與裝置的連接埠清單也會標出自動的線，AI 工具一併回傳來源。佈線頁的「佈線自動推斷」有開關（預設開啟）、立即執行、上一輪結果、建議與已忽略清單。每一筆自動異動都記在稽核紀錄。
- **LibreNMS 也有「未監控的位址」**，跟 Zabbix、Checkmk 一樣：整合頁操作欄的按鈕列出 IPAM 有主機名稱、但這台 LibreNMS 沒在監控的 IP（整合有設限定子網路就只看那些網段），可以匯出。被監控的判定：IP 是 LibreNMS 裝置的主要 IP、LibreNMS 的 hostname 直接填這個 IP，或 IP 所屬的 jt-ipam 裝置已對應到 LibreNMS 裝置（同一台機器的其他介面 IP 也算）。API：`GET /librenms/instances/{id}/coverage-gap`。
- **子網路的「偵測強度」多了「對端點防護友善」**（客戶回報：偵測全開時 Symantec Endpoint Protection 會跳出通知並封鎖掃描代理）。勾了作業系統或連接埠偵測時，掃描代理用 nmap 做作業系統指紋、快速掃前 100 個常用埠並做 SMB 探測，端點的入侵防護會判成攻擊。友善模式不做作業系統指紋與 SMB 探測、放慢速度、只看判斷設備類型用的十幾個埠，banner、網頁標題與憑證照讀；作業系統與設備類型的判讀會比較不準。預設仍是「一般」。需要掃描代理 1.23.0（代理會自動更新；舊代理照一般強度掃）。疑難排解頁新增一節說明如何在端點防護排除掃描代理。

### 變更
- 移除兩筆已經不需要的 `pnpm audit` 豁免（GitHub issue #60）：braces 那則已被撤銷，minimatch 那則的受影響範圍不含 lock 檔裡的 3.x 與 11.x。拿掉後 `pnpm audit` 仍然沒有弱點。
- **「進階」選單裡相關的排在一起**：組織（租戶、聯絡人）、線路與實體（電路、ASN、佈線、電力、無線網路、站對站 VPN）、名稱與憑證（網域、DNS 記錄、憑證派送）、防火牆與 NAT、虛擬化，最後是連線管理與 MAC 位址。「佈線」「電力」回到「進階」裡（1.0.23 曾移到機櫃旁），電路換成自己的圖示。

### 修正
- **SNMP 鄰居要用系統名稱比對時，拓樸圖與鄰居清單會出錯**：用系統名稱比對裝置時引用了不存在的裝置欄位，只要有鄰居對不到管理位址或 MAC 就會失敗。寫佈線自動推斷時發現並修正。
- **Zabbix、Checkmk 的「未監控的位址」沒有照限定子網路**：網頁送出的是 `subnet_ids[]=…`，伺服器讀不到，清單其實是全站，畫面卻寫「在限定的子網路範圍內」。網頁的 API 呼叫現在一律用重複同一個 key 傳陣列（`subnet_ids=a&subnet_ids=b`），其他有同樣疏漏的呼叫也一併修好。
- **Docker 映像又能建置了**：前端階段用的是 `npm install`，這個專案是 pnpm 管理，npm 會直接失敗（「Cannot read properties of null」）。改成跟一般安裝程式一樣，用 pnpm 照 lock 檔安裝。

## [1.0.23] - 2026-11-22

> **升級會多花一點時間：** `jt-ipam.sh upgrade` 現在會先停止網站與背景作業、記下每一筆資料，跑完資料庫升級後逐筆比對才重新開放。有資料遺失或被改動時會停在這裡（網站維持停止），並印出還原備份的步驟。

### 新增

#### 機房、電力與佈線
- **機房與電力的表格跟其他頁一樣能排序、匯出**：機房詳情、機櫃電力卡、失效模擬的每張表格都能點標題排序，也能匯出。機房的裝置清單在後端排序（名稱、機櫃、狀態、第一個 IP），換頁順序不會亂，匯出會帶全部頁。機房佈線的兩端、追線路徑、IP 詳情的實體線路卡片、資料檢查都改成全站一致的「裝置@埠」，@ 用綠色、裝置名稱可點進裝置。
- **AI 對話接上機房摘要與失效模擬**：問某個機房時，AI 拿到的是跟機房詳情同一份摘要（未入櫃、位置衝突、規劃電力），機房清單的裝置數也改用同一套有效位置。問「A 迴路斷電會怎樣」時，AI 跑的是跟畫面同一份失效模擬，不會自己從截斷的清單加總。
- **迴路失效模擬**：供電迴路清單與機櫃電力卡每一路都有「失效模擬」，算出一條或多條迴路整條斷電時會怎樣。接在上面的每台裝置（各機櫃與未入櫃都算）只會得到四種結果之一：可轉移、失去供電、剩餘容量不足、無法判斷，並寫出原因。只有剛好兩顆電源、而且確認單顆撐得住整機的裝置才會轉到另一路；兩顆接同一路會一起斷；三顆以上、自訂模式、負載未知、另一顆沒接線都列「無法判斷」，不猜。存活迴路依規劃容量從頭重算，有未知時標「至少」。只是計算，不會真的斷電，也不會改任何資料。
- **配線面板埠位圖**：有正面 / 背面埠的裝置，連接埠清單旁多一個「面板埠位」檢視。正面、背面各一排；點一個埠會標出它登錄的對應埠（不依編號推測），並顯示兩邊的線標以及配對是已登錄、沒有還是只有單邊；「追蹤完整路徑」會從兩側的纜線穿過面板一路追下去。連接埠清單也會顯示每個埠的線標。
- **IP 詳情的實體線路**：新的「實體線路」卡片列出這個位址可以追線的連接埠，包括裝置上 MAC 相同的網卡、交換器學到這個位址的埠，各有「追線」按鈕顯示完整路徑。IP 只掛在裝置上時，從那台裝置的埠挑一個；完全沒有關聯時說明「尚未對應裝置或連接埠」。不會拿在不在線來推定實體線路。
- **平面配置兩個人同時編輯也安全**：機房詳情與機櫃頁編輯的是同一份機櫃座標。存檔時會確認中間沒有別人存過；有的話會說明並提供重新載入，不會蓋掉別人的配置。調整了還沒存就離開頁面會先問；換底圖時會問機櫃位置要保留還是清除（新圖的比例或方向可能不同）。
- **端到端追線**（依實體交接包的佈線規格）：每條纜線多一個「追線」按鈕，側欄左邊是選的那條線，右邊是從 A 端或 B 端出發、第一段就是這條線的完整路徑。每一段標明是纜線、面板內部對應（不計纜線）或邏輯對應（bridge），最後給總數。提早停下來時會說明原因：面板埠沒有背面對應（例如「F1 沒有登錄背面對應」）、只有規劃中或已除役的線、同一埠有多條已接線（列出候選、不任選）、環路、超過 64 段、對端是外部標籤、對端的埠不存在，或是看不到的裝置（不顯示名稱）。裝置頁的連接埠追線也顯示同樣的原因。只走已接線的纜線；以前會隨便拿第一條。
- **纜線清單的篩選**：可依機櫃、狀態篩選，可「只看未填線標」；機房、機櫃、裝置的條件要落在同一端；篩選條件寫進網址，可以把篩好的清單分享出去。狀態 connected 的文字從「已連接」改成「已接線」，避免被看成「在線」。
- **機房詳情**（依實體交接包）：點機房名稱或地圖標記會開啟詳情頁，編輯另有按鈕。
  - **總覽**：機櫃、裝置（含未入櫃數）、關聯 IP 與已知規劃負載；機房平面配置，點機櫃會顯示預覽（裝置數與負載）；待處理資料（未入櫃的裝置、負載未填寫、位置歸屬待確認、機櫃沒有地點），點了會開對應的清單；以及本機房機櫃表。
  - **平面配置**（跟機櫃頁同一個編輯器）、**機櫃**、**裝置與 IP**（可篩在機櫃、未入櫃、位置衝突、機櫃沒有地點，可搜尋）、**電力**（機房內裝置的規劃負載、各迴路的本機房分配與全迴路分配）、**佈線**（房內、跨機房、對端位置未明的已接線纜線，以及各機櫃的纜線數）。
  - 裝置依**有效位置**歸屬：在機櫃裡就算機櫃所在的機房，沒入櫃才看裝置自己的地點。兩者不一致時兩邊都列位置衝突，但只算一次，也不會自動改資料。機櫃沒有地點的裝置不算進任何機房。機房清單的裝置數也用同一套規則。
  - 數字只算這個帳號看得到的。電力與佈線是全域資料，需要全域讀取；沒有權限時頁籤會明講。
- **裝置、迴路、機櫃的規劃電力**（GitHub issue #54：「一個裝置有兩個電力迴路，整個機櫃的設備電力能依迴路加總嗎？」；依實體交接包的電力規格重做）：
  - 三件事分開：**PSU 額定容量**（電源埠原本的值）不是負載，也不加總；**整機規劃負載**整台只填一次；迴路的**規劃容量**是人工確認的瓦數。兩顆 800 W 電源的 500 W 伺服器算 500 W，不是 1,600。
  - 裝置頁的「**電源**」：規劃負載、數值依據（人工估算、原廠資料、量測參考）、供電模式、單路能否承擔全部負載、是否納入（不納入要寫原因），以及每顆電源的分攤比例。「**平均分攤**」會先說明這是假設才套用，不會自動存成 50 / 50。預覽顯示各迴路分到幾瓦；接線檢查列出接在同一個迴路或沒接線的電源，並提醒不同迴路不代表上游電源各自獨立。未知可以存，不會被當成 0。設定與分攤一起存，別人剛改過時會擋下。
  - 這一版以前填的電源瓦數標「**舊值，請確認**」，因為以前畫面只寫「瓦數」；不會自動變成負載。
  - 機櫃頁的「**電力**」卡片：已知規劃負載、資料完整度（已填負載 / 納入的裝置）、沒接線的負載、各迴路的本機櫃分配與全迴路分配對照規劃容量，以及可篩「未填寫」「接線問題」、可匯出的裝置明細。資料不完整時總量是小計、使用率標「至少」，不會顯示成安全。
  - 電力頁的迴路表格改成「規劃負載 / 規劃容量」加狀態（低於警戒、達警戒、超過容量、資料不完整、未設定規劃容量）；迴路表單多了規劃容量、警戒百分比與容量依據。不再拿電壓 × 電流當可用瓦數。插座表格與插座選單顯示完整位置路徑與接著哪顆電源。
  - 配電盤還有迴路、迴路還有插座、插座還接著電源時不能刪除，不再靜靜斷掉這些關聯。
  - AI 工具 `list_power` 用同一套計算，並說明數值是規劃值、不是量測。

#### 介面
- **所有表格都能點標題排序**：其餘 26 個有表格的畫面（API 金鑰、權限指派、IP 變更評估、服務清單、Kubernetes、OpenStack、Hyper-V、ESXi、Check Point、網路工具、維護排程、移轉、系統匯出 / 匯入、登入工作階段、聯絡人、子網路範圍、批次匯入裝置等）都能點標題排序，依畫面上看到的內容排（翻譯後的文字、嚴重度等級、IP 數值）。IP 變更評估清單與服務清單是後端分頁，改由後端排序、跨頁正確。守門測試確保之後新增的表格不會漏掉排序。
- **選單把「佈線」「電力」移到「機櫃」「機房 / 地點」旁邊**（以前在「進階」裡），佈線換成接頭圖示，不再跟機櫃一樣。

#### 升級
- **升級資料核對**（實體交接包的 P0 規則：原地升級不得遺失既有資料）：`jt-ipam.sh upgrade` 在遷移前先停止寫入（後端與 jt-ipam 的排程），記下每一筆機房、機櫃、裝置位置、電力、佈線、裝置與 IP 的關聯、權限，遷移後逐筆、逐欄比對，平面圖檔比內容摘要。纜線兩端互換、未知瓦數被補成 0，就算筆數一樣也抓得到。升級前就存在的資料問題分開列，只有新出現的才算失敗。有任何差異時升級會停下來，印出怎麼還原剛才的備份，並讓後端與排程維持停止。清冊與報告放在 `/var/lib/jt-ipam/upgrade-checks/`，權限 0600。也可以單獨執行：`python -m app.cli.upgrade_verify snapshot / compare`。

#### VPN 與無線
- **站對站 VPN 通道可以新增、編輯、刪除**（以前 VPN 清單沒有任何按鈕，手動記的通道建了改不了、刪不掉）：VPN 頁與「進階 > 電路 > 站對站 VPN」頁籤共用同一份清單，有新增、編輯、刪除，表單可填類型、狀態、兩端裝置（可搜尋）、位址、演算法與說明，類型與狀態以文字顯示。防火牆同步來的通道維持唯讀，因為下次同步會蓋回去。類型或狀態填錯時直接說填錯，不再誤報成名稱重複。VPN 頁上那顆按了沒反應的「重新整理」拿掉了，電力頁頁籤上方多出來的那顆也拿掉了。
- **無線連線有畫面了**（「進階 > 無線網路」以前只有 SSID 表格，點對點連線的 API 早就有）：新的「無線連線」頁籤可以新增、編輯、刪除，填兩端裝置（可搜尋，不只第一頁）、SSID 與距離。SSID 表單也可以填認證方式、VLAN 與租戶，表格會顯示。

#### Kubernetes
- **Kubernetes 整合**（管理 > 外部系統整合 > Kubernetes），唯讀，用 ClusterRole 只有 get / list 的 ServiceAccount（頁面提供設定檔；也可以貼內嵌資料的 kubeconfig，用 exec 外掛的雲端驗證會明確拒絕）。讀的是會佔用或撞到實體網段的位址；叢集內部的 Pod IP 不收。

  #### 讀哪些資料
  - **節點**：對應既有 IP 紀錄作為主機名稱來源，Ready 當上線證據（預設採信，升級的站台也是），providerID 連到既有的 OpenStack（或其他）VM。
  - **佔用實體網段的位址**：LoadBalancer 與 externalIPs 的位址，以及是哪個 namespace / Service 在用；Pod 次要網卡的位址（Whereabouts 的配置、Multus 的 static 位址）；Egress IP（OVN-Kubernetes EgressIP 含目前所在的節點、Cilium egress gateway、Antrea Egress）；API 位址本身是 IP 時的 API 伺服器位址。
  - **位址集區**：MetalLB、Cilium、Calico（allowedUses 是 LoadBalancer）的 LB 集區、Antrea 的 ExternalIPPool、Whereabouts 集區與 Multus 的 host-local 網段，落在子網路裡時建成用途為「保留」的位址範圍（每個叢集可關，刪叢集時一併移除）。
  - **網域名稱**：Ingress、Gateway API（Gateway 的 listener、HTTPRoute、GRPCRoute）與 OpenShift Route，以及每個名稱指向的位址；也會出現在「對外開放服務」的 FQDN 檢視。
  - **叢集網段**：節點的 podCIDR、Calico 的 Workload 集區與 ServiceCIDR。Calico 集區不 NAT 也不封裝的標成可直接路由；叢集也可以標成「Pod 網段可直接路由」（Cilium native routing、BGP）。可路由的 Pod 網段顯示對應到哪個子網路，不算衝突。

  #### 出現在哪裡
  - 異常偵測新類別「**Kubernetes 位址衝突**」：佔用沒登記的位址、位址在 DHCP 範圍裡、集區跟 DHCP 重疊或含使用中的位址、不可路由的叢集網段跟子網路重疊、名稱在 IPAM 同步的 DNS 裡指向別的位址、節點的位址 IPAM 沒登記，以及兩個叢集之間的衝突（同一個位址、位址集區重疊、可路由的 Pod 網段重疊）。
  - IP 詳細資料的卡片：是哪個叢集的節點、哪個 Service 或 Pod 在用、哪些名稱指向它，或落在可路由的 Pod 網段裡。
  - IP 變更評估列出節點與 API 伺服器位址（高：kubelet 憑證、etcd、每份 kubeconfig 與 API 伺服器憑證都綁著它）、Service、Pod、Egress IP、位址集區，以及 DNS 記錄要一起改的名稱。
  - AI 對話 / MCP：新工具 `list_k8s`（可依叢集、位址、名稱或網段查），`get_ip_detail` 也帶 Kubernetes 的資料。

  #### 唯讀帳號的升級
  - 後來加的資源都是選用：還在用第一版 ClusterRole 的帳號照樣同步，叢集頁會列出缺哪些權限（叢集沒裝的不列），重新套用設定檔後就會讀到。
  - 選用的資源 API 讀不出來（例如 CRD 的轉換 webhook 掛了）時只略過那一項，錯誤顯示在叢集上，其他資料照常同步。

  #### 測試
  - k3s（MetalLB＋內建的 Traefik，真的 Ingress 控制器）與 kind 裡的上游 Kubernetes（上游的 Cilium、Gateway API v1.3、Calico、Whereabouts、OpenShift Route、OVN-Kubernetes EgressIP、Antrea、Multus CRD）實測過；`scripts/k8s-test-target/run.sh` 起這兩個測試靶。
- 依 DHCP 自動建立的位址範圍，對帳時不再刪掉別的整合建立的範圍（Kubernetes 集區需要）。

#### Checkmk
- **Checkmk 整合**（管理 > 外部系統整合 > Checkmk），跟 Zabbix 一樣是監控面的唯讀補充：
  - 主機與 IP 的對應作為主機名稱來源；主機狀態作為上線證據（只有 UP 算，時間用 Checkmk 的最後檢查時間；預設採信，升級的站台也是）；停機排程；Checkmk 沒監控的位址。
  - 只讀監控資料，所以自動化帳號用內建的 Guest user 角色就夠；讀「設定」要更高的權限，權限不夠時 Checkmk 會靜靜回空的，不會報錯。
  - 網站網址可以直接貼瀏覽器上的網址；少了網站名稱存檔就擋下。「測試連線」顯示版本、版本別、網站與看得到幾台主機。
  - IP 變更評估、IP 探測頁、戰情室的監控覆蓋、上線長條圖、系統匯出 / 匯入也都認得 Checkmk。
  - 對 Checkmk 2.4（Raw）與 2.5（Community）實測過；`scripts/checkmk-test-target/run.sh` 起這兩個測試靶。

#### 合規
- **軟體物料清單（SBOM）**，CycloneDX 1.5 格式，可匯入 Dependency-Track 等弱點管理工具：
  - 每個站台：「管理 > 版本資訊」的「下載 SBOM」，或執行 `jt-ipam.sh sbom [--output 檔案]`。內容是這台主機實際安裝的 Python 套件（後端相依只寫最低版本，可能比發版時新），含授權與相依關係，以及打包進畫面的 npm 套件（取自 `pnpm-lock.yaml`，含 SHA-512）；開發工具不列。
  - 每個版本：推送版本 tag 時 CI 產生 SBOM、對 CycloneDX 1.5 schema 驗證，連同 SHA-256 附在該 tag 的 GitHub Release（沒有 Release 就依 CHANGELOG 那一版的段落建立）。

### 修正

#### 佈線與電力
- **跳接面板配對、連接埠與插座重複占用**（實體交接包的佈線檢視）：
  - 改面板配對（F1 從 R1 改成 R3）後 R1 還指著 F1，清掉配對時對方也還指回來，追線可能走到已經不存在的配對。現在兩邊一起改；要配的埠已經有對象時先問，確定後清掉原本那一對；配對只能是同一台裝置的兩個埠。
  - 一個埠可以接兩條已接線的纜線、一個插座可以接好幾顆電源。現在都會擋下（兩個人同時操作也一樣）；規劃中、已除役的線不算，改成已接線時重新檢查。
  - 接兩個埠以前要分三次呼叫，第二端被擋下時會留下半條線。現在一次完成，被擋下就什麼都不建。連線視窗的裝置選單改成搜尋，不再只列前 500 台。
  - **資料檢查**（佈線頁、電力頁，管理員）：列出以前就存在的問題，接了多條已接線纜線的埠、接了多顆電源的插座、不對稱的配對、缺端點的纜線、直接記著裝置的舊式插座。只讀，不會自動修改或刪除。
- **新增纜線跟編輯同一份欄位**：新增視窗只有類型與標籤，顏色、長度、狀態、說明要建好再編輯一次；現在兩邊共用同一組欄位。新增時的裝置選單可以搜尋全部裝置（以前只載前 500 台），表格的狀態欄也翻譯了。
- **機櫃預設呈現面、連接埠排序沒有輸入框**：機櫃的「呈現面」（正面 / 背面）有存卻沒有欄位，示意圖也不照它顯示；機櫃表單多了「預設呈現面」，示意圖打開時照它顯示。裝置連接埠的「排序」（連接埠清單照它排）也多了欄位。
- 電力頁：插座與迴路的欄位改成跟頁籤一樣的「配電盤」「供電迴路」（以前欄位寫「配線盤」）；迴路的相位不是單相 / 三相、或供電不是交流 / 直流時回 422，不再是伺服器錯誤。

#### 表單
- **自訂欄位的值可以填了**：管理員可以替子網路、IP、裝置定義自訂欄位，但沒有任何表單能填值；而且只要定義了一個必填欄位，之後新增子網路、IP、裝置就一律失敗。現在子網路、IP（新增與編輯）與裝置的兩個表單會依欄位型別（文字、整數、小數、是否、日期、單選、多選）顯示輸入框並標示必填。送出時只帶目前有定義的欄位，定義沒載到就整個不送，不會誤清掉既有的值。
- **電路、供應商、VPN 上的聯絡人加了之後可以修改**：以前角色改不了（只能移除再加），決定清單順序的優先序也完全沒地方填。現在每一列有編輯鈕可以改角色與優先序，新增視窗也多了優先序。
- **進階模組：API 有、表單沒有的欄位**：供應商多了 ASN、客戶入口網址與 NOC 聯絡方式（電路頁本來就會顯示 NOC 聯絡方式，卻沒地方填）；聯絡人多了職稱、地址與租戶（電路頁的快速新增本來就會送職稱）；租戶群組與聯絡人群組多了上層群組，上層設成自己或子群組回 422 `parent_cycle`。
- **填得進去、清不掉的欄位**：裝置的製造商 / 型號 / 序號、地點的地址、VRF 的 RD 清空後存檔，舊值還在（空欄位沒送出，後端當作沒改）。現在會清掉；前端加了守門，檢查所有編輯表單。
- **新增 IP 時表單上大部分的設定沒有存**：新增視窗跟編輯一樣顯示主控台開關（SSH、SFTP、RDP、VNC、noVNC、BMC、RustDesk）、主控台出口、略過的掃描項目、「上線狀態跟著所屬設備」、「略過 PTR」與「DHCP 伺服器」，但只送了十來個欄位，後端新增時也沒存跳板、中繼代理與略過的探測（新增時選的跳板會靜靜不見）。現在全部會存，檢查跟編輯相同（主控台出口只能選一種、中繼代理要是掃描這個子網路的那台）。
- **單位的「顯示名稱」可以填了**（表單資料裡有、存檔也會送，畫面上卻沒有輸入框，所以永遠改不到）；單位列表也多一欄「顯示名稱」。新增 / 編輯對話框、IP 位址頁的篩選、戰情室與 ISOinsight 裡還寫成「客戶」的地方都改成「單位」，跟選單一致。
- **區段的兩個編輯表單一致了**：區段列表的表單有「上層區段」沒有「嚴格模式」，區段頁剛好相反，標籤用詞也不同。現在共用同一份：名稱、說明、上層區段、單位、排序、嚴格模式（說明照實寫：jt-ipam 只在 phpIPAM 相容 API 回報這個設定）。區段頁的上層選單會載入全部區段，不只前 500 個。
- 區段的上層不能再設成自己或自己底下的區段（以前會接受，形成循環）；API 回 422 `section_parent_cycle`，上層選單也排除這些區段。區段頁存檔失敗時顯示原因，不再一律說網路錯誤。

#### 權限與帳號
- **角色授權對機房、機櫃、裝置、單位、區段有效了**（客戶回報：LDAP 帳號掛了內建的「系統管理員」角色仍不能新增機櫃，按鈕提示要管理員，一定要打開帳號的「管理員」開關才行）。這幾類的寫入端點只看「管理員」開關，角色給的授權完全沒用到。現在：
  - 「系統管理員」角色可以新增、修改、刪除全部；「網路操作員」可以新增與修改裝置（刪除要對裝置有 admin）；被指派某個機房的人可以在那個機房新增機櫃與裝置。
  - 新增要這一類的修改權限，或對選的上層有修改權限（機櫃的機房；裝置的機櫃、機房或單位）。區段、單位、機房要整類的權限。
  - 看不到的上層一律回「找不到」；把裝置掛到某個單位要對那個單位有修改權限；機櫃換機房、裝置換單位要對它有 admin、對目的地有修改權限。
  - 批次刪除逐筆檢查。裝置匯入與租用設備仍只限管理員。
  - 「新增」按鈕照同一套規則（`GET /auth/me` 新增 `create_types`），不能按時說明缺什麼權限。
- **LDAP 管理員群組的比對方式變多了**（同一位客戶：設了管理員群組，登入登出還是一般使用者）。以前只認使用者直接所屬群組的完整 DN。現在不含 `=` 的那一行當群組名稱；Active Directory 上經由別的群組間接屬於管理員群組也算。
  - 系統設定的「測試帳密」會顯示是不是管理員、比對到哪一個設定值與方式，以及目錄回傳的群組。
  - 外部帳號「管理員」開關的說明寫出群組在哪裡設定、登入時會改寫開關，以及只要管理資料的話在「權限指派」給角色就夠了。

#### 其他
- **通知設定裡 Kubernetes 位址衝突這個事件沒有名稱**（畫面直接顯示 `notify_ch.ev.anomaly_k8s_conflicts`）。加了守門測試，每個通知事件三種語言都要有名稱。
- **網頁與 API 不同源時，下載的檔名變成預設值**（SBOM、憑證）：檔名所在的回應標頭沒有開放給瀏覽器讀。
- **網頁與 API 不同源時，建立 IP 變更評估一律「連線失敗」**：瀏覽器的預檢不接受 `Idempotency-Key` 標頭（戰情室的 `X-Warroom-Token` 也一樣）。同源的站台不受影響。新增測試確認網頁送出的每個標頭都在允許清單裡。
- **編輯 NAT 規則按儲存一律失敗**，訊息是「Extra inputs are not permitted (type)」（GitHub issue #59）：編輯表單跟新增一樣會送「類型」，更新的端點卻不收。現在編輯時可以改類型，驗證跟新增相同；名稱、類型、協定送空值時回清楚的 422，不再是伺服器錯誤。
- 上線長條圖：只有 Wazuh 或 Zabbix 證明上線的日子，以前不會往後延續；這兩個來源也會過期，現在跟掃描代理一樣算數（加 Checkmk 時發現）。

### 變更

- **「憑證已更換成功」改成一批一則**（使用者回報：憑證換新的那個半夜，通知頻道每台代理各跳一則，連續七則）。憑證派送代理與無代理推送的成功先記下來；同一張憑證的新版 10 分鐘內沒有新的成功（或最早一筆已經等了一小時），就送一則，列出這次換好的每個目標，例如「web-01（pdm）、pve-01（pve）、proxy-01（nginx）」。推送失敗照舊立刻通知。
- **「IP 位址」頁提示未納管的位址**（客戶新站台開了掃描，IP 清單卻是空的，畫面上沒有任何說明）。掃描代理看到沒有 IP 紀錄的位址時，上方說明有幾個、在哪些子網路，以及怎麼自動收錄（掃描代理的「自動收錄未登錄的 IP」，預設關閉是為了讓「未授權 IP」偵測有作用），並附上到掃描代理與各子網路的按鈕。可以關掉，在這台瀏覽器不再出現。新端點 `GET /api/v1/addresses/unmanaged-summary`。
- 子網路 IP 指示計的「未納管」圖例寫出那個開關的名稱與位置；儀表板異動趨勢與 DNS 比對群組的「排除 DHCP 範圍」說明，補上沒有整合的 DHCP 伺服器要在哪裡手動新增範圍（子網路頁「位址範圍（集區）」›「新增範圍」，用途選「DHCP 集區」）。

## [1.0.22] - 2026-11-11

> **編輯 admin 帳號之後登不進去：** 1.0.21 以前可能把 admin 的 email 存成空白，而 email 空白的帳號登入會 HTTP 500。升級後就會修好；升級前要先登入的話，在 jt-ipam 主機上執行：`sudo -u postgres psql jt_ipam -c "UPDATE users SET email='admin@localhost' WHERE username='admin' AND email='';"`

### 修正

#### 帳號
- **沒有 email 的帳號無法登入**（HTTP 500）。email 從 1.0.16 起是選填，但登入後回傳的使用者資料仍要求至少 3 個字元。
- 儲存使用者（例如改密碼）時，安裝程式預設的 admin email `admin@localhost` 被判成格式錯誤，因為檢查要求網域要有「.」；把 email 清空才存得進去，結果就踩到上面的登入錯誤。
  - 現在接受 `@localhost`、`@local`、`@lan` 這類單段的內部網域。

#### NAT 規則（[#58](https://github.com/jasoncheng7115/jt-ipam/issues/58)）
- 來源 IP、目的 IP 與裝置的下拉只載第一頁（500 個位址、200 台裝置），站台大一點時後面的選不到，打字也搜不到。
  - 現在改到後端搜尋；編輯時已選的那筆不在第一批結果裡也會補抓。
- 表格上的位址與裝置名稱由清單 API 帶，不再顯示 ID 前 8 碼。

### 變更

#### 表格隔行底色
- 右上角佈景選單的「表格隔行底色」讓表格一行白、一行淡色，淺色主題下資料很多時比較好對焦。
- 預設關閉、存在瀏覽器，每個人自己決定；淺色、深色都適用，固定欄位不透明，滑過整列照樣反白。

#### 整合
- CubeCOS / OpenStack 不再標示 Beta：CubeCOS 開發團隊已實際搭配 jt-ipam 測試。一般 OpenStack 仍以 DevStack 驗證。

## [1.0.21] - 2026-11-08

> **Windows 派送代理：** 1.0.20 附的 1.2.0 完全無法執行，中文版 Windows 上還另外被註解弄壞（見「修正」）。已經更新到 1.2.0 的代理沒辦法再自己更新，請在那台主機上再執行一次安裝指令。Linux 派送代理、掃描代理、RustDesk 代理不受影響。

### 變更

#### 已經裝好的代理不必重裝就會驗證 jt-ipam
**做法**
- 代理更新後，還沒驗證伺服器的會自己改成驗證，不必到每台主機重跑安裝指令。
- 不帶代理金鑰抓 jt-ipam 的信任資料，先試系統 CA，不行就釘選憑證。
- 實際用新設定連得上才換，所以中間有負載平衡器時維持原狀。

**換憑證**
- 每台 jt-ipam 現在有自己的身分金鑰（加密存放，系統匯出會帶走）。
- 代理會記下它；jt-ipam 換憑證時，只有這把金鑰簽過、而且連得上的新憑證，代理才跟著換。

**設定與稽核**
- 系統設定的「代理自動驗證 jt-ipam」，預設開。
- 每個改成驗證的代理在稽核記錄留下 `agent_tls_verified`。
- 新端點：`GET /api/v1/agent-trust`、`GET` / `PUT /api/v1/system/agent-auto-pin`。

**版本**
- 派送代理 0.4.177（Linux）/ 1.3.0（Windows）、掃描代理 1.22.0、RustDesk 代理 1.4.0。

#### 憑證推送
**進度**
- 推送進行中，右下角「背景作業」面板逐一列出已完成的步驟（✓ / ⚠ / ✗ 與原因）和目前階段，做完保留完整步驟。

**結果講清楚**
- 沒做到的步驟顯示警示與原因，不再打勾（沒有確認位址、推之前推之後都連不到、關閉了確認）。
- 確認位址連不到時寫出原因：DNS 解析不到、被拒絕、沒有回應、TLS 交握失敗、被對外連線規則擋下。
- OPNsense 換網頁管理介面憑證又沒填確認位址時，推完連 API 網址確認一次：看到新憑證算確認；還是舊的只警示、不換回。

**畫面**
- 「推送到設備」頁籤有篩選、欄位、匯出、排序與分頁，跟「派送代理」頁籤一樣。
- 標示「未驗證」的代理可以點，打開已選好釘選憑證的安裝指令。
- 頁面說明與整合說明文件註明 OPNsense 網頁管理介面的憑證已在真機驗證。

#### 拓樸與機櫃
- IP 拓樸圖每一種模式左下角都有縮圖總覽，跟 IP 變更評估的關係圖共用同一個元件；外框與隱藏的節點不畫，節點少時不再塞滿。
- 機櫃圖：裝置群組標籤與另一面提示放在同一欄；群組標籤改成群組色外框；匯出與對外嵌入的 SVG 一致。

#### 裝置群組
- AI 對話與 MCP：`list_devices` 加上 `group` 篩選（`*` 列出所有有群組的裝置），每列帶群組名稱、類型與角色。
- 裝置詳細資料的「裝置群組」卡片改成對齊的表格（成員、角色、機櫃位置），本機那列加底色，共用 IP 在下方。

### 修正

#### 代理
- **Windows 派送代理 1.2.0 無法解析**：雙引號字串的子運算式裡寫了空字串，PowerShell 會讀成跳脫的引號。1.3.0 已修正；測試現在會實際解析每一支 PowerShell 腳本。
- **中文版（Big5）Windows 上的派送代理**：Windows PowerShell 5.1 讀沒有 BOM 的腳本時用系統編碼，代理裡的中文註解會連後面的換行一起吃掉，下一行程式碼就變成註解。1.0.20 因此整支無法解析；1.0.19 起 WinRM 的錯誤訊息那行也被吃掉。代理腳本改成只用 ASCII，並加守門測試。已在 Windows 11（繁體中文、PowerShell 5.1）實測：未驗證的代理會自己釘選伺服器、跟上 jt-ipam 簽過章的換證，冒牌的則拒絕，而且不會送出金鑰。

#### AI 對話
- **答非所問**（問某個 IP 誰在用，卻回答整個網段的使用率）。上下文長度 16384 時工具清單就用掉約 12,700 token，查一筆資料多的結果後超過上限，Ollama 丟掉最舊的訊息，也就是使用者的問題。
  - 這次的問題也寫進系統提示詞，Ollama 不會丟它。
  - 送出前估算放不下就先縮短工具結果（JSON 實測約 2.5 字元一個 token），並在回答註明。

#### LLM 設定
- 先選「OpenAI 相容端點」再填網址，存檔後不再跳回 Ollama。
- 有設嵌入模型伺服器時，嵌入模型清單改列那台的模型；網址欄移到模型選單上面。

#### 拓樸
- 網卡綁定跨兩台交換器的主機（同一個 MAC 在兩張卡，例如 LACP 接堆疊或 MLAG）兩條線都畫，並放進雙接群組。
- 常用子網路已被刪除、歸檔或看不到時，子網路篩選不再顯示一串 ID、圖也畫得出來。

#### 版面
- iPad：頁面剛載入時下方不再多出一大片空白。
- iPad 橫向：詳細頁的欄位標題不再被擠成一字一行；表格寬度不到約 960px 時改成一列兩組。
- IP 詳細「各來源最後出現」：長的來源名稱在括號前換行，不再壓到時間欄。
- 表單欄位的說明文字緊貼在欄位下方。
- 51 個畫面共 134 個文字按鈕補上圖示，並加守門測試。

## [1.0.20] - 2026-11-06

### 升級注意
- **前端建置不再跑型別檢查**：8 GB 的主機上，型別檢查（vue-tsc）超過 Node 預設約 2 GB 的記憶體上限而中止，升級時前端建置會失敗。正式建置改成只打包，並把 Node 上限調到 4 GB；型別檢查留在開發與 CI。

### 新增
- **新增網域時，網域欄位右邊多一個「探測」按鈕**（使用者要求）。查 RDAP 與 DNS，把查到的資料填進還空著的欄位：註冊商與它的網址、DNS 託管（從 NS 推測）、到期日、綁定的服務（從 MX 推測郵件服務、網站、SPF、DMARC）。已經填的不蓋掉，按儲存之前不會存檔。沒有 RDAP 的頂級網域（.io 等）照樣填 DNS 查得到的部分。
- **裝置群組：堆疊、HA 與叢集**（客戶：兩台 N2048P 做成堆疊，沒辦法標成同一組，堆疊的管理 IP 也只能掛在其中一台）。每台成員維持獨立的裝置（機櫃位置、連接埠、序號），用群組把它們綁在一起。
  - 群組頁籤的「說明」按鈕講清楚群組是什麼、各類型什麼時候用、欄位與規則。
  - **裝置 › 群組頁籤**（管理員新增與編輯）：類型（堆疊、HA 主備、HA 雙主動、叢集）、成員的角色與序號、代表裝置、整組共用的 IP。
  - **共用 IP**（堆疊管理 IP、HA 虛擬 IP）歸群組、掛在代表裝置上。IP 表單多「共用給群組」，裝置欄會鎖住；從 IP 表單、裝置表單、裝置匯入或同步改成別台，會被擋下或放回代表裝置。
  - **機櫃圖**：同一櫃的成員用群組顏色的括線框起來，標「名稱 2/3」；點開列出成員與「另有 N 台在機櫃 B」，點了切到那一櫃。匯出與對外嵌入的 SVG 畫同樣的括線。
  - 裝置清單多「群組」欄，裝置詳細資料多「裝置群組」卡片，IP 詳細資料標「由群組共用」，拓樸圖在成員之間畫一條標群組名稱的連線。
  - IP 變更評估在還有成員正常時，不把共用 IP 算成受影響；異常偵測不把共用 IP 在成員 MAC 之間切換當成異常。系統匯出 / 匯入會帶上群組，AI 工具也查得到。
- **DNS 比對群組可以排除 DHCP 範圍與自訂的名稱、IP**（使用者要求）。
  - 「排除 DHCP 範圍」預設不勾；勾了之後，對應 IP 落在子網路「位址範圍」裡用途為 DHCP 的紀錄不比對（含整合偵測到後自動建立的範圍）。DHCP 動態登記的名稱常會一台有、一台還沒有。
  - 「不比對的名稱」與「不比對的 IP」由管理員自己加：FQDN 可用 `*.example.com` 代表底下所有名稱；IP 可填單一位址、CIDR 或 `起-迄` 範圍。A / AAAA 看紀錄的 IP，PTR 看反解名稱代表的 IP 與它指向的名稱。
  - 存檔後馬上重新比對；看不懂的項目會說出是哪一個。
- **Windows 派送代理把憑證鏈放進正確的存放區**（客戶問：p12 內含根、中繼、伺服器憑證，在 Windows Server 裝完還要逐個歸類）。以前只裝伺服器憑證，中繼與根憑證留在檔案裡沒裝，IIS 可能不送中繼憑證，用戶端看到不完整的憑證鏈。
  - 中繼憑證自動放進「中繼憑證授權單位」；已經在的不重複加入，不是 CA 的憑證不碰。
  - 根憑證預設不裝：部署設定加 `DEPLOY_<N>_INSTALL_ROOT=true` 才放進「受信任的根憑證授權單位」。加信任根會改變主機信任的對象，只有企業自己的私有 CA 需要。
  - **部署後驗證憑證鏈**：在主機上用 Windows 的方式建一次鏈（IIS 送出的中繼憑證就是從這些存放區拿的），同步結果寫出「驗證通過」、「缺中繼憑證（寫出缺哪一張的發行者）」、「根憑證有附上但沒安裝」或「憑證過期」。
  - 同步結果寫出每張放到哪裡。Windows 代理 1.2.0（會自動更新）。
- **AI 判讀、AI 巡檢可以各自接不同的 LLM Server**（使用者要求）。以前三種用途只能共用一台 LLM Server、各自換模型。
  - 「管理 › LLM / AI」的判讀、巡檢卡片多一個「這個用途使用不同的 LLM Server」，打開後填供應商、位址與金鑰，模型清單改列那一台上的模型。
  - 沒打開＝沿用基本設定（對話＋嵌入）那台，既有安裝升級後行為不變；關掉會把那一組位址、供應商與金鑰一起清掉。
  - 金鑰加密儲存，畫面只顯示「已設定」，稽核紀錄不留明文；思考檢查會逐台檢查。
- **AI 對話回答「功能在哪」時附上「前往」按鈕**（使用者問「可以直接給點選連結嗎」）。按鈕在回答下方，點了在站內切到那一頁；頁面支援時直接切到對應的頁籤，詳細頁則連到它的清單。
  - 連結由畫面地圖產生、不是模型寫的網址；帳號沒權限開的頁面不給按鈕。
  - 存在對話歷程裡，重新打開舊對話也看得到。

### 安全
- Windows 派送代理安裝腳本開頭的用法說明寫出了「下載後直接執行」的一行指令，被 EDR 常用的 YARA 規則判成可疑（規則不分是不是註解）。說明改寫，加守門測試。
- **派送代理確認連到的是真的 jt-ipam**（使用者問「有人偽造自己是 jt-ipam 憑證 server」）。以前的安裝指令一律關掉 TLS 驗證（`curl -k`、`JT_IPAM_INSECURE`），能攔截網路的人可以假冒 jt-ipam，拿走代理金鑰，或推一支「新版代理」讓主機以 root / SYSTEM 執行。
  - **安裝指令釘選 jt-ipam 的憑證**：畫面讀取這台 jt-ipam 實際出示的憑證（只連本機），安裝指令帶上指紋。Linux 用 curl 的 `--pinnedpubkey`，Windows 比對憑證的 SHA-256；寫進代理設定，之後每次連線都檢查，不符就在送出金鑰前停止。自簽憑證也能用。
  - jt-ipam 用公開 CA 的正式憑證時，改用一般的憑證驗證；「不驗證」仍可選，但會標出風險、不再是預設。
  - **自我更新要驗章**：代理只安裝用 jt-ipam 簽章金鑰簽過的新版（Linux 用 openssl、Windows 用 .NET 驗），假冒或被入侵的伺服器都推不了腳本。Linux 代理 0.4.176、Windows 代理 1.1.1。
  - **清單標出還沒驗證伺服器的代理**：派送代理多一欄「伺服器驗證」（釘選、憑證驗證、未驗證、未驗證（舊版）），滑過去有修法。既有代理在主機上重新執行一次安裝指令就會加上釘選，部署設定不變。

- **掃描代理、RustDesk 代理也確認連到的是真的 jt-ipam**。這兩支代理的安裝指令以前一律帶 `JT_IPAM_INSECURE=1`，問題跟派送代理一樣。
  - 安裝指令同樣預設釘選 jt-ipam 憑證的公鑰（`JT_IPAM_PIN`）。代理每次連線（含主控台中繼）都在送出金鑰之前比對，三個代理頁面用同一套選擇。
  - **自我更新只安裝 jt-ipam 簽章過的版本**，用純 Python 驗章、不靠 openssl。掃描代理 1.21.0、RustDesk 代理 1.3.0。
  - 清單多一欄「伺服器驗證」。掃描代理的安裝程式重跑時改成沿用設定檔裡的金鑰與其他設定：已安裝的主機執行「安裝說明」裡「已安裝的主機」那行指令就能補上釘選，不用重設金鑰。

### 修正
- **掃描代理指派子網路會默默從別台代理搬過來**（客戶：遠端站點的子網路被搬到本機代理，本機到不了那個網段，裡面的位址好幾週都判成離線）。子網路選單現在標出每個子網路目前由哪台代理掃描，儲存前跳確認、列出會從哪台搬過來；API 沒有確認就回 409，稽核記下原本是哪台。
- 拓樸圖預設只畫常用子網路時，篩選欄只看到「+1」。標籤改成只放 CIDR、至少顯示第一個，工具列下方說明「預設只畫常用子網路」，並有「顯示全部子網路」按鈕。
- 系統設定的「IP 變更評估」與「維護排程」卡片被塞進兩欄，說明幾個字就折一行；改成跟其他卡片一樣一列一個設定。
- 系統匯出 / 匯入：剛進頁面還在統計筆數時，「產生匯出檔」反灰卻沒說原因。現在會顯示正在統計（失敗可重試），按鈕旁邊寫出暫時不能按的原因；匯入的「分析」按鈕也一樣。
- 機櫃圖卡片標題沒有圖示；守門測試改成檢查裝置頁上的每一張卡片。
- AI 對話的回答有時出現 `$\rightarrow$` 這種 LaTeX 寫法而不是箭頭（選單路徑寫成「進階 $\rightarrow$ 電路」）。常見的 LaTeX 符號現在直接顯示成字元（→、⇒、×、≥ 等，程式碼裡的不動），也告訴模型選單路徑照畫面地圖的寫法用 ›。
- 用 IP 搜尋裝置找不到：裝置搜尋只比對名稱、型號、序號、說明。現在也比對 FQDN 與連到這台的 IP（只算看得到的 IP），裝置頁與裝置群組的成員選單都適用。裝置頁不再於瀏覽器裡把伺服器結果再過濾一次（靠非主要 IP 命中的裝置會被藏起來），從別頁帶 `?q=` 進來也改成伺服器端搜尋，不再只在第一頁裡找。
- 機櫃整排以「獨立卡片」並排時，另一面提示裡的「切換到背面」按了沒反應（客戶：單櫃可以、多櫃不行）。合併卡片本來就正常，獨立卡片現在也會整排一起切換。
- 儀表板「IP 指示計」卡片跟旁邊的「IP 使用率」同高時，下面空一大片；現在內容填滿整張卡片。
- 派送代理的安裝指令手動反白複製時換行不見，貼到 PowerShell 會出錯；現在保留換行。
- 文件站英文、日文的頂列排不下一行時會折成兩行，連 logo 都被擠成兩行。現在量寬度，放不下就把連結收進選單；頂列可以比內文寬，三個英文標籤改用縮寫。
- 文件站有些標題與程式碼註解沒有翻譯，三種語言都顯示同一段中文或日文（整合導入頁三張卡片的標題、講座標題、排錯頁十幾個註解等）。全部改成依語言切換，並加守門測試。

## [1.0.19] - 2026-11-04

### 新增

#### 戰情室資訊展示模式
給不允許看到紅字或問題的單位。在戰情室設定開啟「資訊展示模式」。
- 看板只呈現現況與數量：不顯示告警、異常、離線、失敗與到期日。
- 異常與曝露、採集健康、可用性、AI 巡檢完全不播放：電視的選單上沒有，資料也拿不到。
- 其他主題拿掉問題內容：標題列的數字改成總量（已登記 IP、子網路、DHCP 集區、DNS 比對群組、憑證、主機、VM）；沒有優先處理事項、警示標籤、監控缺口與關聯待補；憑證只寫有幾張；統計只顯示上線的位址；頁首的資料時間不會變紅字。
- AI 情報只播報現況：沒有 WARNING、持續關注與來源狀態。提示詞要求 AI 不用問題字眼，用了就重寫，再不行改用系統摘要。資訊展示模式有自己的播報流，切換後不會播到一般模式寫的內容。
- 問題資料在伺服器端就拿掉，不是只在畫面上藏起來。
- 只影響戰情室：告警、通知、異常偵測與其他頁面照常運作。切換會留稽核記錄。

#### 憑證重新簽發（CA 出事、要全面換憑證時）
起因是某家公開 CA 的中繼憑證不合規，它簽的網站憑證全部要重新簽發。拿到新憑證之後的幾個步驟原本要手動處理，現在都能在 jt-ipam 完成：
- **上傳新版可以不附私鑰**：已經有版本時私鑰留空，就沿用目前版本的私鑰（重新簽發或續約沒換金鑰時）。系統會檢查新憑證跟私鑰是否成對，不成對會講清楚是「簽發時換了金鑰」。
- **匯入 PFX / P12**：上傳對話框多一個「PFX / P12」，取出憑證、私鑰與中繼憑證；密碼只用來開檔，不儲存、不進稽核。PFX 裡沒有私鑰時同樣沿用目前版本的私鑰。
- **依簽發者篩選**：憑證清單多一欄「簽發者」與一個簽發者下拉篩選，文字篩選也比對簽發者。CA 出事時馬上查得到哪些要換。
- **Linux 代理換上後實際連線確認**（代理 0.4.175）：reload 之後連到指定的位址，確認服務送出的是新憑證；不是的話把檔案換回原本的、再 reload 一次，回報失敗。以前設定測過、reload 成功就算 ok，服務其實還在送舊憑證（例如另一個 server 區塊用別的路徑）也看不出來。
  - nginx、Apache 這類一台有多個站台的服務，只有在設定檔填了 `DEPLOY_N_VERIFY`（或「產生設定檔」填了確認位址）才確認，避免猜錯 SNI 把換對的憑證誤判後換回。
  - Proxmox VE / PMG / PBS / PDM、Cockpit、Webmin 一個埠只送一張憑證，預設就確認本機。
  - 換之前就連不到時不換回，訊息寫「未確認」。郵件服務用 `smtp://`、`imap://` 開頭做 STARTTLS。
  - 有 openssl 就用 openssl，沒有就用 curl 讀出對方的憑證（curl 7.88 以上）。
- **派送失敗也會發告警**：代理套用失敗時回報的是新版的指紋，以前「飄移」告警因此比對不出來；現在回報失敗就發通知，並附上代理回報的原因。

### 修正
- IP 變更評估沒有檢查 pfSense 的 NAT：pfSense 在「同步規則」打開時會同步 NAT port forward，但變更評估沒把它算成 NAT 來源，環境裡只有 pfSense 的 NAT 時整個 NAT 檢查被跳過，改 IP 不會提醒「這個位址有 port forward」。現在 pfSense 開了同步規則就算 NAT 來源。
- 憑證派送頁幾個小問題：簽發者欄太窄，同一家 CA 的新舊中繼（只差最後的年份）被截成一樣；設了自動抓取來源的憑證，操作欄最右邊的刪除鈕被切掉；派送代理「已部署 / 回報」的提示只寫 failed，現在附上代理回報的原因（例如確認失敗、已換回）；推送步驟明細有 7 個步驟顯示英文內部名稱（補了翻譯，並加守門測試）；簽發者篩選把自簽憑證列成主機名稱，改成「自簽」；幾個對話框的按鈕補上圖示。
- DHCP 集區使用率（GitHub issue #57）：同一台伺服器在同一個網段設了好幾段發放範圍時，每段被當成一個集區算。FortiGate 從第一段開始發，第一段一定先滿，整體只用了一半多就報 91%、發「集區快用完」。現在同一個來源、同一個網段的各段合併計算：
  - 戰情室位址容量的集區卡片列出每段範圍，使用率是合計；「集區快用完」通知也以合計為準，訊息寫出每段範圍。
  - Kea / ISC（含 OPNsense、pfSense）在一個 subnet 下設多個 pool 也一樣合併。來源沒有網段資訊時照舊一段一個。
  - 子網路的「位址範圍」頁照樣一段一列。
  - 已知限制：Kea 只發給特定裝置類型（client-class）的 pool 也會被合併，看不出那一段先滿。
  - 升級後通知的識別方式改變，舊的會自動清掉；當時已經超過門檻的集區會再通知一次。
- 憑證推送到防火牆（外部審查，逐條對照程式確認）。審查說「自動推送沒接排程」不成立（同步排程每輪都會跑），其餘都確認後修正：
  - **OPNsense**：帶中繼憑證鏈的憑證會被拒（OPNsense 一次只收一張）。現在中繼 CA 先匯進信任庫（同一張只匯一次），只送伺服器憑證。重啟網頁管理介面回 403 / 404 / 500 以前記成成功，現在算失敗；只有重啟當下斷線才算預期。
  - **Palo Alto**：commit 會套用整份候選設定。現在有別人待提交的變更就不動；填了「commit 的管理員帳號」時用 partial commit。commit 失敗會把候選設定換回原本的；逾時代表結果不知道，不亂動並回報工作編號。關掉自動 commit 時狀態是「已寫入，待 commit」，不驗證也不換回。
  - **FortiGate**：換回原本的憑證時沒檢查設備的回應。同時換管理介面與 SSL VPN 時兩個都確認；只換 SSL VPN 又沒填確認位址時標「未確認」，不會拿管理介面判斷而誤換回。
  - **pfSense**：網頁管理介面重啟時斷線不再當失敗，改由連過去確認，沒換上照樣換回。
  - **Palo Alto 與 OPNsense**：換的憑證不一定是管理介面在用的那張，改成只確認使用者填的確認位址；沒填就標「未確認」、不換回（以前拿管理介面來判斷，可能誤判後換回）。表單的確認位址下方有說明。
  - **推送到設備**頁籤加上 Beta 標籤（還沒在每一家的真機上驗證過）。
  - **全部**：換回之後再確認一次是否回到原本那張（沒回去就標「換回未確認」）；手動推送與排程不會同時推同一台。
- 憑證推送目標：「自動推送」開關加上說明（憑證有新版本時下一輪排程同步自動推送、失敗隔 1 小時再試；關閉時只在按「立即推送」時才推）。
- AI 對話答不出位址後面是哪台虛擬機：問誰占用了印表機的 IP，只回答 MAC 是 Proxmox 的、在上行埠後面，但系統明明有每台 VM 網卡的 MAC。現在 `trace_mac` 回傳網卡 MAC 相符的 VM / CT（名稱、VMID、節點、叢集、平台、狀態、作業系統），`get_ip_detail` 回傳這個位址的 MAC 是哪台 VM，以及哪台 VM 的 guest agent 回報用了這個 IP（IP 衝突的另一方），`mac_history` 也補上節點與 VMID。VM 資料的權限跟 `list_vms` 一樣（全域讀取）。
- AI 對話在系統明明有答案時說「沒有資料」。工具現在多回傳：
  - **沒有 IP 記錄的位址**：`get_ip_detail`、`search_ip`、`investigate_ip` 不再只回「查無」，改列出誰看到它在用（`unregistered`：掃描代理目擊、ARP 的 MAC 與對應的 VM、回報用了它的 VM、DHCP 固定分配）。
  - **IP 衝突而 VM 沒有 guest agent**：`get_ip_detail` 列出最近 7 天 ARP 上用這個 IP 的每個 MAC（`arp_macs`），標出記錄上的那個，其他的說得出是哪台 VM。
  - **MAC 是誰的**：`trace_mac` 補上用這個 MAC 的 IP 記錄、裝置連接埠與 DHCP 固定分配。
  - **維護中**：`get_ip_detail` 與 `get_device` 列出目前涵蓋它的維護。
  - **虛擬化主機與路由器**：`get_device` 補上跑在上面的 VM、電路、VPN 通道與租用設備資料。
  - **子網路的 IP**：`list_subnet_ips` 第一頁補上有在用、但沒有記錄的位址（`unmanaged`）。
  - **搜尋 MAC**：搜尋框與 `global_search` 也找得到 VM 網卡與裝置連接埠上的 MAC。
  - 調查不再把重疊網段裡另一個子網路（看不到的那邊）同一個位址的 ARP MAC 與 DHCP 固定分配給只被授權部分子網路的帳號。
  - VM、ARP、DHCP、電路、VPN、租用資料需要全域讀取，與清單工具相同。
- 儀表板「IP 可用性」的編輯追蹤清單（客戶回報，字型放大時）：已選的 IP 把每一行塞滿，搜尋框沒有位置打字；搜尋出來的位址太多，清單超出畫面選不到；對話框被撐高，儲存與取消被擠出畫面。現在已選的固定一行（其餘收成「+N」）、下拉清單依視窗高度設上限、完全符合的位址排第一、已選的不再列在清單裡（以前清單會捲到它們、把符合的那筆捲掉），對話框內容在裡面捲動、按鈕一定看得到。戰情室顯示範圍、IP 變更評估與權限指派的多選框也改成標籤只佔一行。
- 「下一個可用 IP」會把有在用、只是沒有 IP 記錄的位址配出去。子網路指示計早就把它們畫成「未納管」（最近 7 天掃描代理目擊或 ARP 看得到），但找可用位址的地方只看 IP 記錄。現在所有挑可用位址的地方都會跳過：配發下一個可用、IP 申請核准、AI 工具 `find_free_ip` / `find_free_ips`、Proxmox VE SDN 用的 phpIPAM 相容 `first_free`。AI 工具另外列出被跳過的位址（`skipped_in_use`：來源、最後看到、MAC），AI 不會以為系統沒有這份資料。

## [1.0.18] - 2026-11-02

### 修正
- 裝置的關係圖：點 IP 卡片是拿那個位址去 IP 清單搜尋，198.51.100.21 會連 .214、.217 一起出來，也看不到這台的其他 IP（例如管理網段上的 iDRAC）。現在裝置有好幾個 IP 時，點下去列出這台所有的 IP（主機名稱、網段），點任一個進那個 IP；只有一個 IP 時直接進去。只列看得到的網段。

## [1.0.17] - 2026-11-02

### 安全性
- vue-i18n 10 → 11.4.17：GHSA-83rm-6c8r-g728（10.x 沒有修補版）、GHSA-8rc2-428q-7ww3。
- follow-redirects 1.16.2（GHSA-mrwp-f3q8-3g9p，axios 帶進來的）、vite 6.4.5（GHSA-8g5g-mxqh-grgj）。
- 只在開發工具裡的：glob 與 minimatch 9 / 10 用 overrides 升級；eslint 用的 minimatch 3 沒有修補版，登記在 `.github/audit-allowlist.txt` 到 2027-02-28（不在給使用者的 bundle 裡）。

### 修正
- 站對站 VPN 清單：手機寬度下名稱欄被擠成一行一兩個字；欄位改成有最小寬度、表格可以橫向捲動。
- 維護排程：建立者欄位加索引（migration 0236），刪除使用者時不必整表掃描。

### 變更

#### 戰情室 AI 情報
- 很久沒人看時一打開，先用系統摘要立刻顯示最新數字，AI 寫好再換上。
  - 產生中每 3 秒讀一次，標題列寫「摘要產生中」而不是「過期」。
- 模型回覆先整理（拿掉編號、多寫的則數取前 N 則），而不是整批作廢。
- 本批播報已經寫到的重大事件不再插播。
- 段落放不下時，最上面那則往上滑出並淡出。
- 整個戰情室暫停時，WARNING 輪替與來源狀態換頁也停住；暫停與繼續的閃光顏色不同。
- 重大事件的預設類別拿掉「同一台主機多張網卡」。已經儲存過設定的站台照原本勾的。

#### 電路詳細資料：聯絡人、WAN 位址、租用設備（客戶許願清單；migration 0232）

點電路清單的電路編號進入詳細資料頁。

**聯絡人**
- 電路與供應商各自掛聯絡人；同一個供應商的業務，每條電路都看得到。
- 可以選既有的聯絡人，或在對話框裡直接建一位。
- 四個內建角色：業務、機房現場、NOC、帳務（不能刪，依語言顯示）；也可以自己加角色。

**WAN 位址**
- 關聯到 IPAM 的紀錄：ISP 給的一段（子網路），或不連續的個別 IP；每筆標用途（WAN 位址、ISP 閘道、對端位址）。
- 每個位址列出主機名稱、使用的裝置、NAT 數、最近看到的時間與來源，以及「使用跡象」數。
  - 跡象＝有裝置、有 NAT、最近 7 天內被看到、目前上線，成立幾項就是幾項；這是證據的數量，不是判定，畫面不寫「空的」。
  - 「檢查使用跡象」對這些位址 ping 一次（伺服器端，跟網路診斷工具一樣有限流與稽核）。
- 舊的「固定 IP / CIDR」與閘道文字欄保留；「從舊欄位轉換」把它們轉成關聯（有 CIDR 時優先關聯那一段子網路）。
- 看不到的子網路只顯示「無權限檢視」，不透露位址。
- 做法參考同類軟體：NetBox 不讓電路直接掛網段（看不出哪些位址可用），這裡兩種都收，而且都是真的 IPAM 紀錄。

**租用設備**
- 裝置頁多一張「租用資訊」卡片：向哪個供應商租用、掛在哪條電路（選了電路會帶出供應商）、要不要歸還、歸還期限、備註。
- 電路詳細資料列出掛在這條電路的租用設備。

**IP 變更評估（規則第 6 版）**
- 改電路關聯到的 IP 時列「需變更」；只是落在電路的位址段裡列「僅供參考」。同一條電路的舊文字欄不再重複列。
- 除役租用設備時列「除役後要歸還」。

**其他**
- AI 的電路工具多回傳 WAN 位址、聯絡人與租用設備。
- API：`GET /circuits/{id}/detail`、`POST / DELETE /circuits/{id}/addresses`、`POST /circuits/{id}/addresses/from-legacy`、`/contact-roles`、`PATCH / DELETE /contact-assignments/{id}`、`GET / PUT / DELETE /devices/{id}/lease`。
- `POST /contact-assignments` 的 `object_type` 只收 provider、circuit、vpn_tunnel、device、location、customer、section、subnet，而且物件要存在（以前任何字串都收）。
- 裝置頁「電源埠」卡片的標題補上圖示。

#### 站對站 VPN 跟電路一起管（客戶許願清單）
- 電路區多一個「站對站 VPN」頁籤，跟「進階 → 站對站 VPN」是同一份清單；VPN 名稱連到新的 VPN 詳細資料頁。
- VPN 詳細資料：兩端裝置與端點、加密與驗證、聯絡人（例如對端公司的窗口，跟電路一樣設定）。
- 「跑在哪條電路上」：VPN 端點是電路關聯的 WAN IP、或落在電路的位址段裡時自動列出；端點是名稱時不推。
- AI 的 VPN 工具多回傳聯絡人與承載的電路。
- API：`GET /vpn-tunnels/{id}/detail`；聯絡人的 `object_type` 用 `vpn_tunnel`。

#### 網域管理（客戶許願清單；migration 0233）

選單「進階 → 網域」：註冊了哪些網域、在哪家註冊商、何時到期、NS 與 DNS 託管在哪、綁著哪些服務。

**自動查詢（RDAP）**
- 註冊商、註冊日、到期日、NS、註冊狀態用 RDAP 查（照 IANA 的清單找各頂級網域的伺服器）；每個網域大約一天查一次，管理員也可以立刻重新查。
- 不支援 RDAP 的頂級網域（例如 .io、.jp、.cn、.de）標「這個頂級網域沒有 RDAP」，到期日用手填的；查得到時以 RDAP 為準。
- 查失敗（連不上、限制次數）只記原因，上次查到的資料保留。
- 沒有手填 DNS 託管時，從 NS 推測（Cloudflare、AWS Route 53、Azure DNS、GoDaddy、HiNet⋯），畫面標「推測」。

**到期通知**
- 到期前 30、14、7、1 天與到期當天各通知管理員一次（站內、Email、通訊軟體照通知矩陣的「網域即將到期 / 已到期」）；續約後到期日變了就重新從頭算。
- 剩幾天以站台時區（`APP_TIMEZONE`）的日期算。

**畫面**
- 清單：搜尋、新增、批次新增（貼上很多網域，建立後逐筆查 RDAP 並顯示進度）、全部重新查詢、欄位選擇、匯出。
- 詳細資料：註冊資訊、NS、註冊狀態、綁定的服務，以及相關的 DNS 區域與憑證（憑證只給管理員）。
- 新增與編輯用同一個對話框；註冊商只記帳號名稱與管理網址（只收 http / https），**不存密碼**。

**其他**
- AI 工具 `list_domains`；作業頁多「網域 RDAP 查詢」。
- API：`/domains`（清單、新增、批次新增、詳細資料、修改、刪除、`POST /domains/{id}/rdap`）。讀取要全域讀取，寫入與查 RDAP 只限管理員。

#### IP 頁的對外路徑（客戶許願清單；migration 0234）
- IP 詳細頁多一張「對外路徑」：網際網路 → WAN 位址:外部埠（承載的電路）→ 防火牆（NAT 規則）→ 交換器接入埠 → 內部主機:內部埠（裝置或 VM 所在節點）。
  - 每一段由資料推出：NAT 規則、電路關聯的 WAN 位址、交換器 MAC 表（看到 MAC 最少的埠，跟戰情室 WARNING 的位置同一套）、虛擬化平台；推不出來的段落不畫。
  - 從內部主機或外部位址的頁面看都是同一條；停用的 NAT 不畫；沒有 NAT 轉發時卡片不出現。
- 可以在防火牆與交換器之間插入中間設備（WAF、負載平衡器、反向代理、路由器…）：選一台裝置或直接填名稱，可調順序、刪除；虛線框表示手動。要對子網路有修改權，留稽核。
- IP 變更評估：除役被畫在路徑上的裝置時，提醒更新那條路徑。
- API：`GET /addresses/{id}/exposure-path`、`POST / PATCH / DELETE /addresses/{id}/path-hops`。

#### IP 頁的 NAT 寫出對應
- 「關聯的 NAT 規則」多一欄「對應（外部 → 內部）」，例如 `203.0.113.3:443 → 198.51.100.70:8443`，目前這個 IP 那一側加粗；另一欄是協定。
  - 外部沒有位址時寫介面（例如 wan），內部是別名時寫別名名稱。
- NAT 清單 API 每筆多 `src_ip`、`dst_ip`（位址文字）。

#### 維護排程（migration 0235）

停機維護時，jt-ipam 不再一直對它發告警。選單多一項「維護排程」，列出進行中、即將開始、已結束的維護。

**哪些不告警**
- 範圍：IP、IP 範圍、子網路、區段（含子區段）、裝置（名下的 IP 與主要 IP）、機櫃、機房 / 地點、單位、整合、掃描代理。
  - 整合或掃描代理連線的主機在範圍內，也算在維護裡。
- 「只靜音通知」（預設）：照常偵測與記錄、畫面標「維護中」，但不發站內、Email 與通訊軟體。「只標示」只在畫面上標。
- 維護期間壞了又在結束前恢復的，什麼都不發；結束時還沒恢復的，那時照常發出。
- 異常偵測的結果多一欄「維護」標出受影響的列；維護開始前就通知過的不重發。
- 維護開始與結束各通知管理員一次（通知矩陣事件 `maintenance.started`、`maintenance.ended`），結束通知寫出期間靜音了幾則、還有幾則沒恢復。

**好用、實務**
- IP、裝置、子網路頁有「維護」按鈕：30 分鐘到 8 小時或自訂，從現在開始。進行中顯示「維護中，到 HH:MM」，可延長、提前結束、查看。
- 有看得到的維護正在進行時，頂端列顯示「維護中 N」。
- 可排定一次，或每週例行（選星期、時段可跨午夜、一定要有到期日）。提前結束與延長都只影響這一次。
- 儲存前先顯示範圍會影響幾個 IP、子網路、裝置、整合、掃描代理；範圍太大要勾選確認。
- 系統設定：一次維護最長時數（預設 168，避免忘了結束告警被長期關掉）、大範圍確認門檻（預設 500 個 IP）。
- 詳細資料頁列出被靜音的告警，每個對象一筆、累計次數。
- 清單每個欄位標題都可以點來排序，可以挑選欄位、匯出，一般寬度的視窗就看得完；自訂時長可選分鐘、小時、天；星期從日開始。
- 選單位置在「作業」上面。

**權限與其他**
- 對範圍內每個物件都有修改權就能建立；IP 範圍、整合、掃描代理只限管理員。看得到範圍內物件的維護，以及自己建立的。
- 全部留稽核，而且看得懂：時間用站台時區、範圍寫名稱，修改只列有改的欄位。AI 工具 `list_maintenance`。
- API：`/maintenance`（清單、摘要、物件目前的維護、範圍搜尋、預覽、建立、立即維護、詳細資料、修改、刪除、提前結束、延長、被靜音的告警、設定）。
- 這版還沒有：讀取 LibreNMS 的維護排程、可用性報表排除維護時段、把維護反向寫回 LibreNMS（規劃中，預設關閉）。

#### 日期選擇器
- 所有日期選擇器面板右下的「清除」「現在」「確定」按鈕都有圖示。
- 月曆從星期日開始。

## [1.0.16] - 2026-10-26

### 新增

#### 戰情室第 12 個主題「AI 情報」（migration 0231）

把可見範圍內的資料整理成短篇播報，在電視上逐字播放。

**數字由系統算，AI 只負責寫**
- 數字、新增與恢復的異常、來源新鮮度都由伺服器計算；AI 對話的模型只負責挑選事實與撰寫。
- 回覆引用不存在的事實、改了數字或寫出沒有的位址就不採用，改用確定性的系統摘要。
- 同一個可見範圍不論幾台電視都只產生一份，只在有人觀看時產生（管理員可打開背景持續產生）。
- 輸入沒有變化時只更新檢查時間；模型失敗時保留上一批，30 秒後重試一次；重播會標出原本的摘要時間。

**版面**
- 兩種版面：三區（現況播報、持續關注、來源狀態），或單欄寬幅的專注版面。
- 段落由上往下長，換下一批也不清掉，放不下的才從最上面移除；重播的段落在左邊標「重播」。
- 拿掉底列：每一則左邊有自己的時間；現況播報的標題列只在不正常時寫狀態（產生失敗、過期、系統摘要、暫停）。
- 來源狀態區的數值變了會換字動畫，換頁時逐列進場。
- 區塊標題不加頻道編號。
- 播這個主題時，點陣、掃描線、雜點與電影掃描帶蓋整個戰情室畫面。
- 輪播時每一則都播過一輪才換下一個主題（還沒有內容時才照主題停留秒數）。

**重大事件 WARNING**
- 觸發的異常類別由管理員選定，預設：IP 衝突、非法 DHCP 伺服器、同一台主機多張網卡、未授權 IP、可疑的變更、防火牆規則劣化、IP 頻繁更換 MAC、類型或 OS 突變、失效 DNS 記錄、重複的 IP 紀錄。
- 異常偵測記錄到後約 15 秒內出現，不等 AI；只亮持續關注那一塊（專注版面是標題下那一列）。
- 未解除期間持續呼吸燈，內容換了有掃描線掃過。
- 寫出在哪裡：實體裝置寫交換器的接入埠（從 MAC 表挑看到最少 MAC 的那個埠，不會寫成上聯埠），VM 寫在哪個節點。
- 異常偵測超過它自己的排程時間還沒跑，才顯示「狀態待確認」（每天跑一次的站台，5 小時前的結果仍算數）；要有明確的解除時間才算「已恢復」。

**設定**（原本的「管理 > 戰情室設定」）
- 最上面說明讓電視停在這個主題的三種做法，並標出使用的 AI 對話模型（沒設定時寫明會改播系統摘要），可直接前往「管理 > LLM / AI」。
- 可調項目：更新間隔、停留時間、版面、輪播或固定、每批則數、播報領域、打字速度、節奏變化、游標、視覺效果、掃描線、雜點、IP 遮罩、背景持續產生。
- 配色：磷光綠、琥珀、冰藍，或自訂六色（檢查對比、可一鍵修正）。
- 警示類別與呼吸燈：旁邊寫出目前異常偵測的排程，不是每 N 分鐘一次時建議修改並可直接前往。
- 即時預覽用固定的示範資料，不呼叫 AI。
- 「立即產生」：正在播的每一台電視的範圍加上自己的範圍都重新產生（60 秒冷卻、留稽核）。
- 不會自動加進既有的播放清單。

**API**
- 新端點 `GET /warroom/intel`、`GET /warroom/intel/events`、`POST /system/warroom/intel/generate`。
- 設定在 `/system/warroom` 的 `intel`。

### 安全性
- 移除沒有用到的 `zod` 相依套件（GHSA-mrhx-c7xc-m3w5：驗證過大的受限集合時會耗盡記憶體；jt-ipam 沒有任何地方用到它）。

### 修正

#### IP 變更評估

**審核**
- 指定的審核人看不到某些需覆核項目（例如只有管理員看得到的 Wazuh 綁定、憑證）時，以前永遠核准不了，錯誤只說「還有 N 項沒處置」。
  - 現在審核視窗先講明，核准與接受風險反灰，要由看得到全部項目的人核准。
  - API 回 `impact_review_items_hidden`；分析結果多 `review_items_hidden`（只說有，不說幾項）。
- 有阻擋項目時，審核視窗以前仍預設「核准」，審核人逐項選完處置才被擋；現在一打開就說明不能核准，預設選退回修改。
- 退回修改或駁回時，申請人的通知帶上理由；計畫頁最上方也顯示誰在什麼時候退回、理由（以前只在歷史頁籤）。
- 覆核紀錄與匯出帶審核人名稱。
- 刪除送審中的計畫後，審核人的通知會一起清掉；打開已刪除的計畫只能檢視，不再顯示「覆核」。

**關係圖**
- 阻擋項目畫紅框並列進圖例，明細標「阻擋」。
- IP 申請節點標出來源。
- 說明裡提到舊位址的 IP，不再被寫成「新位址已登記在 IPAM」。
- 同一對物件的多條關係合成一條線，文字不再疊在一起。

**待辦、原因與證據**
- 新位址被佔用、有 IP 申請這類衝突，掛在前置的「確認新位址」底下，不再生出「更新活動的引用」「更新 IPAM 的引用」；用詞改成「更新引用：DNS（2 項）」。
- 原因裡的單一來源會翻譯（以前印出 `scanner`）。
- 證據表的來源寫出是哪一台整合（「DNS · corp-ns1」），同一筆紀錄在兩台伺服器上不再像重複。

**AI 解說與匯出**
- 給模型的資料改用 F1、E1、G1 這類短代號，不再要模型照抄 UUID。用本機中型模型（例如 gemma4）時，以前常因抄錯一兩個字而兩次都退回範本摘要。
- 匯出的表頭（「處置 / 嚴重度」等）改用半形斜線。

#### 其他
- IP 申請清單：「建立時間」改成本地時間格式（以前直接印 ISO 字串），並多一欄「申請的 IP」。
- 打開不存在的網址會顯示「找不到這個頁面」並可回儀表板，不再整頁空白。
- ISC DHCP 說明與憑證派送範本改用半形斜線。
- 繁中介面與文件的「保存」改為「儲存」（「保存期限」改「保留期限」）。

### 變更

#### 戰情室
- **P 鍵釘選目前主題**：到時間只在這個主題的資料頁之間輪播、資料照常更新，不會像暫停那樣停住；再按一次恢復輪主題。
  - 頁首顯示「已釘選」；電視的按鍵說明與戰情室設定頁的按鍵表都列出來。
  - 釘選在只有一頁的主題時，底下的進度條改成來回掃描的光點（到時間也不會換任何東西，倒數沒有意義）。
- **大數字翻牌**：變大時新的數字由下往上翻，變小時由上往下翻，只翻有變的位數，帶一下光暈；降低動畫時直接換。
- **過場效果與大數字字體**（戰情室設定）：
  - 過場效果：滑動、淡入淡出、縮放、上升、擦除、翻頁。
  - 大數字字體：預設 Exo 2，另有 Inter 與內建的科幻字體 Orbitron、Rajdhani、Share Tech Mono、Audiowide；選單直接用該字體顯示，寬體字會自動縮小讓數字放得下。
  - 字檔隨系統打包，不連外部字型服務。
  - 頁面下方的大數字（統計、服務、資產等）也套用大數字字體。
- **頁尾**：
  - 主題只寫名稱，不再加 01、02 編號；數字鍵照播放順序跳，按鍵說明改成「直接跳到第幾個主題（依播放順序）」。
  - 主題太多放不下時，最後才把沒在播的名稱截短。
  - 換主題時主題列的字級與寬度都不變（右側固定保留寬度）；主題之間加細分隔線。
  - 按鍵提示（H）移到最右邊，頁碼與上下頁在它左邊。
- **改設定不用重新整理**：已開著的畫面換頁時會重讀設定（每頁停留秒數、播放清單、語言，最多每分鐘一次）；從清單拿掉的主題會跳過。
- 物件關係的指標改稱「虛擬化物件」。
- AI 巡檢的小標題改用標籤樣式；判斷線索裡製造商與 MAC 保持在同一行。
- 服務主題：「DNS 比對群組」標題與頁碼（「01 / 04」）固定一行，旁邊的圖例放不下就自己換行。

#### 通知矩陣：每個通訊軟體各一欄
- 每個已啟用的通訊軟體（Telegram、Slack、Teams、Nextcloud Talk、Zulip、通用 Webhook）各有一欄，每個事件可以逐一決定要不要發到哪個通訊軟體；沒存過的跟「通知」欄一樣。
- Email 與通訊軟體欄都有「同通知」按鈕，按下去照「通知」欄勾。
- 以前只要事件勾了通知或 Email，就會發到所有已啟用的通訊軟體，也沒辦法設定「只發通訊軟體」。
- 異常偵測、憑證、系統健康、IP 申請、IP 變更評估與失聯 IP 的通知都照矩陣。

#### phpIPAM 相容 API 接 Proxmox VE SDN（migration 0230）
- 區段多一個數字的相容 ID（區段頁看得到，回應裡是 `compatId`），因為 PVE 的「區段」只收整數。
- 路徑結尾斜線可有可無（以前不帶斜線的 PATCH、DELETE 會被 307 轉址，PVE 不跟）。
- 新增 `POST addresses/first_free/{subnetId}/`：幫 VM 佔用下一個空位並回 IP。
- 新增 `addresses/search_mac/{mac}/`。
- `is_gateway` 會設成子網路閘道，搜尋結果也會標出來。
- 用與外掛相同呼叫方式的 Perl LWP 用戶端實測通過。

#### 文件
- DNS 整合改寫成唯讀。README、功能介紹與 API 手冊以前寫「子網路開啟自動 DNS 可以把紀錄推送到 DNS 伺服器」，但這條路徑從來沒有接通；`auto_dns` 註明是保留欄位、目前沒有作用。
- 文件站首頁「畫面導覽」最後加上戰情室（第 15 項）。
- 文件站的功能介紹、整合說明與 BMC / SOL 設定教學，連到部落格的相關文章（DNS 比對群組、IP 探測、OCS Inventory、RustDesk、機櫃層架、BMC SOL）。

#### 其他
- 中文與日文介面的斜線一律改用半形加空白（「 / 」），不再用全形「／」。
- 機櫃圖：「其他」的斜紋改成細、疏、淡的線，2～4U 的設備不再一片密紋看了眼花，1U 一樣認得出來。
- 儀表板 IP 使用率：選不到 4 個網段時，圓環平均撐滿整列，右邊不再留空格。

## [1.0.15] - 2026-10-24

### 新增
- 文件站新增「整合導入」頁（`docs/integrations.html`，每一頁的導覽列都有）：每一套整合一節（共 44 節），寫清楚它讀進來什麼、管理效益、要準備什麼、限制，以及確切的設定位置，三種語言。首頁整合配線圖上的每一項都連到對應的那一節。
- 戰情室新增四個主題，不會自動加進既有的播放清單（到「管理 > 戰情室設定」勾選）：
  - **08 IP 統計**：已登記 IP 分成上線、離線、未知（三者相加一定等於總數；「online (arp)」照儀表板算上線，另外標出只有 ARP 證據的數量），三列共用同一個每格幾筆的比例；IPv4、IPv6 分開算；子網路依直屬記錄數排名；最近 24 小時稽核事件（管理員與戰情室檢視者才看得到，其他人顯示「無權限」而不是 0）。
  - **09 IP 物件關係**：每個資料頁一個 IP 與它的關係鏈（裝置、機櫃、地點、虛擬機、虛擬機所在主機），依關係數挑選；右欄是缺少的連結數量（IP 沒連到已經認領它的裝置、VM 位址沒有 IP 記錄、執行中的 VM 沒回報位址、應上架的設備沒有位置、來源不一致）。沒有虛擬化整合時 VM 相關數字顯示「未設定」。
  - **10 IP 可用性追蹤**：檢視者追蹤的 IP（儀表板可用性清單）在 24 小時、7 天、30 天或 90 天內的狀態，由 IP 異動記錄與每日上線紀錄重建；沒有觀測的日子是未知、只有掃描代理或 LibreNMS 還在看那個子網路時才算離線、同一格有上有下就畫成混合、24 小時內確認的上下切換 4 次以上算不穩定。時間範圍在戰情室設定「可用性主題的時間範圍」選，歷史不夠長時退到涵蓋得到的最大範圍。
  - **11 AI 巡檢結果**：最近一次 AI 巡檢（完成、部分完成、失敗或執行中）與發現，每 10 秒換一項。現在每次巡檢都會記錄結果、粗略的錯誤代碼（不存模型的回覆文字）、批次數與抽樣的物件。沒有完整權限的帳號只看得到證據全部在自己可見範圍內的發現，其餘只說「部分未顯示」、不給數量。
- 戰情室頁尾：播放清單放不下時先縮小項目間距、再把字縮小一級，仍放不下（例如英文的 11 個主題）才只有正在播的主題寫名稱、其他只留編號（名稱在滑鼠提示），不再蓋到右邊的按鍵提示。中文、日文 11 個主題都保留名稱，切到右邊有頁碼的主題也一樣。

### 變更
- 儀表板「IP 使用率」：不再把所有子網路加總成一個圓環（只要有一個 /8 就一直接近 0%，子網路一多就沒有用途），改成最多 4 個子網路各自一個圓環，顯示描述、CIDR、已用 / 總數，顏色跟子網路清單一致（75% 以上橘色、90% 以上紅色；IPv6 只顯示已用數量、不算比例）。卡片內按「選擇子網路」挑選，在伺服器端搜尋（CIDR、位址或描述），跟著帳號存。都不選時卡片標明「自動」，顯示看得到的子網路裡使用率最高的 4 個。只能選、也只會顯示自己看得到的子網路：存檔時與讀取時都會拿掉看不到的（`GET /api/v1/dashboard/subnet-usage`、`PATCH /api/v1/me/preferences` 的 `pinned.usage_subnets`）。`GET /api/v1/subnets` 多了 `q`（CIDR 或描述的子字串，或給位址找出包含它的子網路）。
- guacd build 4 已發佈（release `guacd-1.6.1-pre.d9ec474-4`），`scripts/guacd/SHA256SUMS` 換成 build 4：**Ubuntu 26.10 可以安裝了**；其他 OS 升級時 guacd 會從 build 3 換成 build 4。
- 戰情室偵測到新版會自動重新載入：每 3 分鐘比對版本，新版的網頁與後端都正常回應後才載入（升級到一半不會停在錯誤頁），載入後接著播原本的主題、頁碼與暫停狀態。以前戰情室完全不偵測新版，一般畫面也只是跳「點此重新整理」，電視前沒有人會點。
- 電視顯示權杖改記在瀏覽器的 localStorage：電視每天關機，隔天瀏覽器還原的是已清掉權杖的網址，以前權杖存在 sessionStorage、跟著瀏覽器關閉被清空，就會掉到登入頁。網址列仍然不留權杖；舊版存的權杖會自動搬過去。戰情室設定頁加註說明。
- 裝置關係鏈：沒設主要 IP 時以前抓到哪個就用哪個，常常是 BMC（客戶的 DELL R750 顯示 iDRAC 198.51.100.113，而不是作業系統的 198.51.100.13）。現在主機名稱像 BMC 的（iDRAC、iLO、IPMI、XCC…）排後面，IP 方塊另外標「另 N 個 IP」。
- 裝置頁的機櫃小圖：其他設備維持原本的顏色，本機加粗琥珀框。以前會把其他設備疊一層白色淡化，整櫃變成深淺不一的灰、白字看不到；深色主題下顏色也比機櫃頁淺，因為不在卡片裡的機櫃圖底下墊的是白色。
- 戰情室 AI 巡檢：右邊的證據與建議欄加寬、各段之間拉開間距；焦點只列第一個對象一行加「另 N 項」，不再疊兩個 IP 把證據表擠到貼著標題；主機名稱太長時以省略號收尾（IP 一律完整），時間欄放得下跨日的日期。
- 英文介面的機櫃圖：卡片標題改成單數（以前是「Racks: TYO-R01」），層架的「Top」不再被擠成兩行。
- 機櫃圖：伺服器從灰色改成鋼藍，「其他」（與沒分類的設備）是灰底加斜紋；伺服器和 KVM、抽屜、承板、小主機這類配件不再整櫃一片灰，深色主題下尤其明顯。圖例、匯出 SVG 與對外嵌入的機櫃 SVG 用同一套配色，圖例也加上「其他」。
- IP 拓樸圖「以交換器為中心」：不同網卡各接一台交換器的主機（例如虛擬化主機的 LAN 卡接一台、儲存網路卡接另一台）放進「A + B 雙接群組」，排在兩台交換器中間、兩台各拉一條線；節點卡片顯示「雙接」與每台交換器的連接埠和網卡名稱。同一張網卡在兩台都學到的仍只歸一台（另一條是待確認）。
- 由交換器 MAC 表推拓樸：同一個 MAC 也從交換器之間的上聯埠被學到時（那個埠看得到別台交換器自己的 MAC），排除上聯埠後剩下的那個埠就是它插的地方，即使埠上有好幾個 MAC（主機上的 VM）；裝置埠匯入的網卡 MAC 也算這台裝置的，沒有 IP 記錄的網卡也畫得出來。正式規模的站台因此多找到 12 台以前查不出接在哪台交換器的主機與 VM。
- IP 拓樸圖：子網路方塊依標籤寬度調整（203.0.113.0/24 這類位址以前會貼到邊框），節點詳細卡片的按鈕之間留出間距、加上圖示。
- 作業：細節彈出框（「失敗，點選看細節」與結果標籤）加上「複製」按鈕，一鍵複製整段訊息（有原始資料時一併複製）。
- 憑證派送：OPNsense 的「替換設備上的哪一張」清單每一項顯示狀態（使用中、使用者憑證、未使用）、簽發者與有效日（30 天內到期橘色、已過期紅色），選好後輸入框仍只顯示一行名稱。pfSense 目標也能讀取設備上的憑證，標出網頁管理介面正在用的那張（pfSense 每次都是新增一張，所以是唯讀清單）。讀取按鈕與旁邊的清單同高。
- 戰情室異常：IP 名稱只占一行、卡片平均分配欄高，最後一張不再超出區塊。
- 專案網站首頁：原本單張的儀表板截圖換成三張輪播（儀表板、戰情室、機櫃 U 位圖），每張附三語說明。每 6 秒換一張；滑鼠停在上面、鍵盤焦點在裡面、分頁切到背景或按下暫停鍵時停住，系統設定減少動態效果時不自動輪播；有左右箭頭、圓點、方向鍵與觸控滑動，每張圖跟著語言切換，點圖放大。截圖是 v1.0.14 對虛構的中型站台重拍的。
- `scripts/demo_dataset.py --busy`（要搭配 `--db-url`）把示範資料放大成中型站台，供上面的截圖使用：四個站台、41 個子網路（含 10.x 私有網段）、約 1,900 筆有上線/離線/未知的 IP、掃描代理（其中一台逾時）、117 台裝置把機櫃排滿、兩個叢集共 84 台 VM、90 天逐日存活記錄、兩週的 IP 異動與幾筆待處理異常。名稱都是通用名稱，MAC 都是本機管理位址；不加 `--busy` 時資料集不變。`scripts/docs-shots.mjs` 改從 sessionStorage 讀存取權杖（權杖搬過去之後它一直沒帶到權杖），並新增 `warroom` 與 `hero-rack` 兩張。

### 安全性
- CubeCOS 模擬伺服器（測試工具）寫出回應標頭前去掉換行字元（CodeQL #58）。

## [1.0.14] - 2026-10-23

### 新增
- guacd 預編目標加入 Ubuntu 26.10（build 4）。安裝與升級改以 `scripts/guacd/SHA256SUMS` 實際列出的 build 為準：新的 build 發佈並更新 SHA256SUMS 之前，繼續使用已發佈的 build 3，不會去下載還不存在的檔案。
- Bigstack CubeCOS / OpenStack 整合（Beta，migration 0229），在 管理 → 外部系統整合 → CubeCOS / OpenStack。唯讀：先向 Keystone v3 驗證（帳號密碼加使用者與專案網域，或應用程式憑證），再從服務目錄找 Nova 與 Neutron（可選擇區域與端點類型，CA 憑證選用）。對 Nova、Neutron、CubeCOS 只送 GET，唯一的 POST 是向 Keystone 取得 token。產品選 CubeCOS 時，另用同一個 Keystone token 從 CubeCOS API 讀節點清單；CubeCOS 失敗不影響 OpenStack 的部分。
  - VM 與網卡寫進共用的虛擬化資料表（進階 → 虛擬化 (OpenStack)，平台 OpenStack，多一欄專案；AI 的虛擬機工具也有）。Neutron 的網卡（port）、子網路與浮動 IP 依連線存下來；IP 詳細資料顯示持有這個位址的 OpenStack 網卡（VM、網路、專案、浮動 IP）。
  - 子網路對應：VM 的位址只有在 Neutron 子網路已對應到 jt-ipam 子網路時才連到 IP 記錄（MAC 與主機名稱來源 `openstack`；可選擇自動建立，預設關閉）。同步只有在 CIDR 在這個雲裡唯一、而且範圍內恰好一個 jt-ipam 子網路是這個 CIDR 時才自動對應；不同專案的重疊網段與其他分不清楚的一律留在「待對應」，在「子網路對應」頁籤手動指定（手動指定、包括「不對應」，同步不會覆寫，並記稽核）。浮動 IP 跟著網卡顯示，不當成客體位址。
  - 看得到的範圍：只有 `reader` 角色時 Nova 拒絕列出所有專案（403）也不給主機欄位，jt-ipam 退回 token 所屬的專案，測試結果標示範圍受限（這是權限限制，不算同步失敗）；看不到主機就是「不知道」，不會用猜的。要完整盤點需要 admin 角色或自訂 policy。Neutron 一律不帶 `all_tenants`（帶了 admin 也回 400；admin 不帶就看得到所有專案）。CubeCOS API 沒有唯讀角色（任何 token 都能重開或排空節點），請用專用的 Keystone 帳號，只給看得到所需範圍的最小權限。
  - 完整同步才刪除：VM 在一次完整同步沒出現就移除，網卡與子網路要連續兩次完整同步都沒出現才移除；不完整的同步（任何一頁失敗、403、逾時）一律不刪；退回只讀自己專案時，只會移除 token 所屬專案裡的 VM。
  - Keystone 網址是 http 時，表單與連線頁會標「未加密」並提醒帳密與權杖以明文傳送（DevStack 預設就是 http，所以允許）。
  - 已對真的 OpenStack 驗證（DevStack stable/2026.1、Nova fake 驅動、兩台運算主機）：含分頁的完整盤點、重疊網段、雙堆疊、浮動 IP、reader 退回、應用程式憑證、密碼錯誤、即時遷移加改名仍是同一台 VM。CubeCOS 節點的部分只對照 CubeCOS API 原始碼（v3.1.0）寫的模擬器驗證過，尚未接過真的 CubeCOS。測試靶：`scripts/openstack-test-target`（LXD 裡的 DevStack）與 `scripts/cubecos-test-target`（模擬器）。IP 變更評估涵蓋 Keystone 與 CubeCOS 的位址。
  - 不需要新套件，安裝與升級腳本都沒有變動；伺服器要能連到設定的 Keystone 網址、服務目錄裡的 Nova 與 Neutron 端點，以及 CubeCOS 網址（HTTPS 或 HTTP）。
- Proxmox VE 連線可以取名（migration 0228；既有的帶入叢集名稱或主機名稱），在連線頁編輯；整合清單顯示這個名稱，不再出現兩個一樣的「Proxmox VE」。沒有名稱的整合改顯示主機名稱，不再只顯示產品名。
- 戰情室：未授權 IP 等位址項目附判斷線索（對應到虛擬化平台的哪台 VM、指向它的 DNS 名稱、MAC 廠牌或「隨機 MAC」、MAC）；區塊標題、異常類別、卡片抬頭加上圖示；整合來源改成一個個標籤，燈號和名稱包在一起，不會分不清屬於哪一個。
- 掃描代理：「子網路」數字可以點，彈出這台代理負責的子網路清單（CIDR 可點到子網路頁、說明、是否啟用掃描）；`GET /api/v1/scan-agents/{id}/subnets` 另外回傳含這些欄位的 `subnets`。
- 憑證 → 推送到設備（Beta，migration 0227）：jt-ipam 用 FortiGate、OPNsense、Palo Alto、pfSense 的管理 API 直接把憑證推過去，防火牆上不用裝代理。FortiGate 匯入憑證，可以換上到管理介面與 SSL VPN；OPNsense 直接替換一張既有憑證的內容（refid 不變，引用它的服務一起換）並重啟網頁管理介面；Palo Alto 匯入金鑰對（私鑰先用隨機密碼加密）、改 SSL/TLS 服務設定檔並 commit；pfSense（REST API 套件 v2）建立憑證並換成網頁管理介面的憑證。每次推完會連過去確認對方出示的是新憑證；推之前連得到、推完卻看不到新憑證，就自動換回原本的。憑證有新版時可以自動推（定期同步檢查，失敗的隔一小時再試）。帳密是另外一組有寫入權限的帳號，加密儲存、不會回傳；每次推送都留稽核（不含私鑰），失敗發新的通知事件「憑證推送失敗」。尚未在每一家的真機上驗證過。新的對外連線：到你設定的防火牆管理 API 網址；不需要新套件。

### 變更
- 掃描代理可以改名（名稱仍不可重複；代理靠金鑰辨識）。全站編輯表單的「說明」可以清空了：以前清空的說明不會送出，儲存後又回來（26 個表單，有守門測試）。
- 用詞：拓樸圖與戰情室的「被動學到」改成「從 MAC/ARP 表得知」；戰情室監控覆蓋改成「已對應 IP 的執行中 VM」。
- PVE 主控台（容器的 xterm）：跟 SSH 主控台一樣有 A−／A+ 調整字級，兩邊共用同一個記住的字級。
- SSH 主控台：Linux 主機的 tmux/screen 提示縮成一句。
- 戰情室：判斷線索改成逐項的圖示＋文字（VM、DNS 名稱、廠牌、MAC 各自不折斷，最多兩排）；整合來源標籤的邊框加深；採集健康拿掉「最近備份」，代理條帶上方註明「最近 N 輪掃描負載，一格一輪」。
- 戰情室：判斷線索加上推測的作業系統與設備類型（有 IP 記錄的用設備類型／型號與依來源優先序的作業系統；未授權 IP 用對到的 VM 或連線中的 Wazuh 代理回報的作業系統）。
- 戰情室：右上的資料時間落後太久（連不上，或超過三輪換頁且至少 3 分鐘沒更新）時變紅並加警示圖示；整合來源很多要換行時，第二排對齊第一個標籤，不再鑽到標題底下。
- 作業頁結果欄：RustDesk、GeoIP、Recog、IP 探測、OUI 等作業的結果改成跟其他作業一樣的一排標籤（以前是一句話）；CubeCOS / OpenStack 同步、IP 變更評估、外部 DNS 查詢以前四個數字都是 0，現在顯示各自的數字；匯入作業的「新增」與「總數」也算對了。
- 官網與 README：「憑證派送」補上推送到 FortiGate、OPNsense、Palo Alto、pfSense（Beta）。
- 憑證推送目標：管理 API 網址下方依設備顯示範例；OPNsense「替換設備上的哪一張」不必先存檔，填好網址與 API Key／Secret 就能讀取設備上的憑證（新增 `POST /api/v1/cert-push-targets/device-certs/preview`，只讀、不儲存）；欄位名稱不再換行，下拉選單與按鈕同高。
- 通知用語：「這個整合又同步成功了」等五則恢復通知改成正式用語（例如「先前的同步錯誤已排除，最近一次同步成功」）。

### 修正
- 戰情室總覽：右側優先處理事項很多時會把整列撐高，三個地點時第三個被推出畫面；現在列高固定為可用高度。
- 戰情室異常：右側待處理異常的卡片變高時，左下「對外開放服務的證據」被推出畫面；拓樸、容量、服務三個主題的版面也一併改成列高固定為可用高度。
- 異常偵測「子網段混在同一個二層」：ARP 例子裡兩個位址互用對方 MAC 的合併成一行「A ⇄ B」（同一台主機的兩張網卡），單向的寫「A → B」；交換器 MAC 表同一台交換器、同一個 VLAN 合併成一塊，每個子網段一行「埠 ×MAC 數」，兩個子網段共用的埠標橘色，完整 MAC 滑過才顯示；超過的收在「另 N 筆」。
- 戰情室服務：DNS 比對群組記錄多時，「每格約 N 筆記錄」超出下方格線；改成跟數量同一行，每個來源最多 72 格（原 96）、格子縮小。
- 對外開放服務：同一台防火牆上完全相同的放行規則（介面、方向、協定、來源、目的、埠都一樣）以前列成好幾列、看起來像系統重複；現在合併成一列，標「重複 ×N」，滑過去看得到各條序號，回防火牆把用不到的刪掉。來源不同就是不同的開口，照舊分開列。
- OPNsense 升級時誤報規則異動：升級中規則 API 失敗、退回舊端點時多一層 `rule` 沒解開，20 條規則被當成刪除、多出一條空白的「? any → any」，恢復後又全部加回來，發出兩次異動通知。現在會解開那一層；拿到的規則有任何一列沒有有效 uuid、或從有規則變成零條，就當作沒讀完整，這一輪不更新也不刪除。
- OPNsense 規則同步每輪失敗（「規則清單格式不符（28 列沒有有效的 uuid）」）：新版 OPNsense 的系統自動規則識別碼是 32 位十六進位、沒有連字號，上一版的檢查只認標準 UUID；現在兩種都接受，升級中那種假資料仍會擋下。
- 定期同步的到期判斷容許半個排程週期的誤差：以前設 300 秒的整合常常差幾十秒沒到期、被延到下一輪，實際 10 分鐘才一次；DNS 伺服器改用自己的同步間隔（以前寫死 600 秒，實際 16 分鐘一次）。整合「逾時」門檻至少以排程週期（5 分鐘）的三輪計算，戰情室不會再在「正常」與「逾時」之間跳。
- pfSense 的 REST API 套件不在（pfSense 升級會移除非官方套件）時，同步錯誤直接說明要重新安裝 pfrest，不再貼一段 404 的 HTML。
- 戰情室不再列「只供參考、不通知」的 MAC 換埠（`mac_drift_reference`：VM 遷移、無線漫遊這類例行狀況），時序、清單與數量都不算。
- 憑證推送確認新憑證時的連線改走位址檢查並連到檢查過的位址（`core/net_guard`；守門測試先前失敗）。

### 安全性
- 安裝與升級都會先把 pip 升到 26.2.2 以上：舊版 pip 內嵌的 certifi 仍信任 2026-10 私鑰外洩的 eMudhra（emSign）中間憑證，從 PyPI 下載套件時可能被冒充（只更新系統憑證庫擋不住）。以前升級流程完全不升級 pip，既有站台會一直留著舊版。後端的 certifi 已要求 2026.10.19 以上（不信任受影響的 emSign ECC Root CA - G3）。
- MCP 金鑰的「最後使用」記錄改綁重產時產生的隨機編號，不再用金鑰 SHA-256 的前 16 碼（CodeQL #56，用弱雜湊處理敏感資料）；資料庫裡不再有任何從金鑰衍生的值。既有金鑰在重產前視為同一個「legacy」編號。

## [1.0.13] - 2026-10-22

### 新增
- SSH 主控台：目標是 Linux（OS 家族為 linux，或 OS 猜測裡有 Linux 發行版名稱）時提示把長時間的工作放在 tmux 或 screen 裡：瀏覽器斷線、關掉分頁或閒置被切斷時，SSH 工作階段結束，裡面的程式會跟著被結束；附上用 tmux attach／screen -r 接回的方法，可以按 × 在這個瀏覽器不再顯示。
- 內建角色「戰情室檢視者」：戰情室每個主題都看得到（含原本只有管理員看得到的異常、憑證、採集健康、IP 變更評估、監控涵蓋等統計），其他頁面唯讀；在戰情室以外不比「唯讀檢視者」多任何權限。電視帳號指派這個角色就好，不必用管理員帳號；戰情室設定的顯示權杖旁邊也有提示。
- 權限指派清單（管理 → 權限指派）新增「權限」欄，列出每個帳號的角色與物件層級授權筆數（`GET /api/v1/system/permissions/summary`）；「進階：物件層級授權」收合時，裡面有設定就顯示數字。
- 子網路詳情顯示「機房 / 地點」，點了到地點頁。
- SFTP 與 RustDesk 檔案瀏覽：每頁 1,000 筆（可選 100、500、1,000、5,000），後面還有檔案時清單下方出現「下一頁還有 N 個」按鈕，不會再以為目錄只有第一頁那些。
- 機櫃：看正面時也知道背面有裝置（看背面時反過來提示正面），而且不遮住這一面的裝置。標準機櫃右側多一條提示軌，對齊 U 位標「背 ×N」，連續的 U 用括線（重疊或相鄰的併成一段，同一台只算一次）；層架每層一個提示；KALLAX 格櫃放在對應的格位，那一格正面有裝置時才放到提示軌。點提示會列出那裡的裝置（點了到裝置頁），「切換到背面」直接翻面、保留位置並讓那幾台短暫亮起，機房整排檢視也可以用。背面有裝置不代表正面不能放，放置仍照占用規則判斷。縮圖（裝置頁、儀表板）不畫提示軌。
- Hyper-V、VMware、Proxmox 的整合頁加上「查看虛擬機」按鈕：同步到的虛擬機在另一頁（客戶設好 Hyper-V 後找不到 VM 清單）。
- MCP API 金鑰：設定頁顯示目前這把金鑰最後一次被使用的時間與來源（或尚未有用戶端使用）；7 天內有用戶端用過時，重新產生會先警告它會立即斷線。重產後歸零；每分鐘最多寫一次。
- 戰情室（選單「戰情室」，另開分頁全螢幕）：投射大電視的看板，JT Matrix 風格，依播放清單輪播。總覽依站台（地點、頂層區段或客戶）分組的子網路狀態矩陣（正常、容量警戒、異常、資料逾時、未掃描），旁邊是優先處理事項（未處理的異常、14 天內到期的憑證、DNS 比對差異）；位址容量每頁四個子網路或 DHCP 集區的位址方格（/24 以內一格一個位址，更大的一格代表 N 個並標示），配置率或有效租約使用率與警戒、危險標籤；採集健康每頁四台掃描代理的最近 24 輪（耗時佔週期的比例）、週期與最近回報，加上整合來源與最近一次備份。統計由伺服器計算；看不到的資料顯示「無權限檢視」、不帶數量；逾時的資料畫空心格；資料多時分頁、不縮字（主題頁碼與資料子頁碼分開，每個主題最多輪播 N 頁）。固定 1920×1080 畫布依螢幕縮放（4K 一樣）。換主題時標題與內容一起滑入（前進往左、後退往右；同主題換資料頁只換內容），頁尾上緣的進度線顯示距離下次自動換頁還有多久。按鍵：數字鍵直接跳到該編號的主題（01、02⋯），← → 換主題，↑ ↓ 或 PageUp/PageDown 換資料頁（簡報筆送的就是這兩個；在同一個主題內循環，最後一頁再往下回到第一頁、第一頁往上到最後一頁，自動輪播才會換到下一個主題），空白鍵暫停或恢復（畫面會快閃一下），H 顯示按鍵說明（右下角提示常駐；問號不再有作用）；頁尾的主題名稱也可以直接點。滑鼠沒動時不顯示游標。選單位置在「儀表板」下面。管理 → 戰情室設定：播放清單、每頁停留時間（5 到 600 秒，預設 20）、每主題頁數、分組方式、門檻、語言、降低動畫，以及電視顯示權杖（預設關閉、只能看戰情室、顯示指定帳號的可見範圍、會到期、留稽核）。七個主題都已完成：拓樸每頁以一台設備為中心（有未處理異常的優先、其次連線最多的），用正交關係圖畫出上一層與下一層，登記或監控回報的連線是實線、被動學到或推導的是虛線，右邊是這台的資料與連線；服務頁是 DNS 比對群組（每個來源一塊方格：一致、只有部分來源有、缺少待確認、缺少已確認）、使用率最高的 DHCP 集區（有效租約使用率）、最急的憑證與互斥的到期區間（已過期、7 天內、8 到 14 天、15 到 30 天）；異常頁是近 6 小時依類型、每格 20 分鐘的事件矩陣（新出現、持續中、已消失、沒有事件；觀測資料開始之前畫成「沒有資料」，不畫成「沒有事件」）、待處理異常每頁三筆，以及對外開放服務的證據等級；資產頁每頁兩個虛擬化叢集（一格一台 VM：執行中、暫停或移轉中、已停止、不明）與主機數、執行中 VM 被 Wazuh、Zabbix、OCS 涵蓋的情形，以及進行中的 IP 變更評估計畫依結論分類。升級後新主題會自動加進已存的播放清單一次；管理員之後拿掉的不會再被加回來。戰情室設定新增「顯示範圍」：可以只顯示選定的單位、區段（含底下的子區段）或子網路（選單由伺服器搜尋），套用在總覽、容量、拓樸、DHCP 集區、異常與虛擬化叢集，只會縮小觀看者本來看得到的範圍，頁首顯示「部分範圍：…」（`GET /api/v1/system/warroom/scope-options`）。電視顯示權杖卡片會標出目前實際是否啟用（以存下來的為準），沒選帳號時不能儲存；電視畫面也會說明怎麼啟用。
- 異常觀測（migration 0224）：每次偵測都記下每一筆發現的首次出現、最後出現與消失時間（報告本身只留最新一次），給戰情室的異常時序用；已消失的保留 90 天。
- 共用的整合清單（`app/services/integration_registry.py`），與同步的健康檢查名單一致，有守門測試。
- 虛擬化 VM 清單新增 vCPU、記憶體、磁碟欄（三個平台本來就有同步，只是沒顯示）；Hyper-V 改為讀取虛擬磁碟合計大小（VHD 放在 WinRM 讀不到的 SMB 共享時留空）。沒有回報 IP（沒裝 Hyper-V 整合服務或 guest agent）、但同步時用網卡 MAC 比對到 IPAM 位址的 VM，IP 欄顯示該位址並標「MAC 比對」。
- LDAP／AD：測試連線會一併讀取搜尋起點並辨識是否為 Active Directory，搜尋起點讀不到、或 AD 用了 OpenLDAP 寫法的 `(uid=…)` 時跳警告。
- 合規對照頁新增「資料在哪裡」：資料流向圖（內網：瀏覽器、jt-ipam 伺服器、整合系統、掃描代理、LLM、公司目錄、稽核轉送；外部：哪些是你開啟才送、哪些只下載），以及各類資料存在哪裡、留多久的對照表（稽核記錄、IP 異動記錄、ARP 與 MAC 表、AI 對話歷程、帳號密碼、工作階段、主控台連線、匯出檔與每日備份），數字都對照過程式的預設值。三份 COMPLIANCE.md 一併更新。
- IP 探測頁新增「其他整合系統的對應」卡片：列出各整合系統對這個位址回報的資料（Proxmox、VMware、Hyper-V 的 VM 與平台、節點、叢集；Wazuh、LibreNMS、Zabbix；OCS、RustDesk；DHCP；交換器 MAC 表看到的埠），文字與調查視窗相同，探測前就知道對象是誰。未登記的位址依 VM 網卡的 IP 或 ARP 最近看到的 MAC 比對 VM（`GET /api/v1/identify/ip/{ip}` 回傳 `virtualization`）。
- IP 位址頁與子網路的 IP 頁可以「批次增加裝置」（管理員）：勾選的 IP 中還沒歸屬裝置的，主機名稱、MAC 或主要 IP 對得到唯一一台既有裝置就關聯過去，否則以主機名稱（沒有就用 IP）建一台新裝置並把 IP 關聯給它；同一批主機名稱相同的共用一台，已有裝置的 IP 跳過。新端點 `POST /api/v1/addresses/bulk-create-devices`。子網路 IP 頁的批次按鈕補上圖示。
- Hyper-V 整合：WinRM 支援 Kerberos 驗證（migration 0223），給只開 Kerberos 的網域用。每個連線可選 NTLM 或 Kerberos；Kerberos 時帳號寫成 user@網域（或 網域\帳號 並填領域），主機要寫完整的主機名稱（FQDN），網域控制站依 DNS 自動尋找（AD 的預設）或手動填。伺服器用 kinit 拿密碼換一張票，放在這次專用、用完就刪的憑證快取（密碼走標準輸入，不出現在指令參數裡）再連線；HTTP 5985 一樣全程加密。錯誤分得清楚（密碼錯、沒有這個帳號、找不到 KDC、時間差太多、填了 IP 不是 FQDN）。已用 Samba AD 網域控制站驗證到拿得到 HTTP/<主機> 的服務票（沒有 Windows 主機可測 WinRM 本身）。安裝與升級會補裝 krb5-user、libkrb5-dev 並編譯 pykerberos（pip extra `kerberos`）；裝不起來時 Kerberos 選項會反灰並附修復指令，NTLM 照常可用。新的對外連線：到網域控制站的 TCP 88。
- Microsoft Hyper-V 整合（Beta，migration 0222），在 管理 → 外部系統整合 → Hyper-V。走 WinRM（PowerShell、NTLM；HTTP 5985 訊息加密或 HTTPS 5986）唯讀讀取，兩種連法擇一：
  - 直連 Hyper-V 主機：單機或容錯移轉叢集的每個節點（NTLM 不能從一台節點轉連其他節點，所以逐台連）；叢集 VM 以 GUID 合併，虛擬化叢集用容錯移轉叢集的名稱；
  - 經 System Center Virtual Machine Manager：由 VMM 伺服器一次回傳它管理的所有主機與 VM；其他 VMM 伺服器當備援依序嘗試。
  VM、所在主機、狀態、vCPU 與記憶體、網卡（MAC、虛擬交換器、VLAN）與 IP 寫進跟 Proxmox、VMware 同一組虛擬化資料表，新增「虛擬化 (Hyper-V)」頁；客體主機名稱與 OS 取自 KVP（或 SCVMM），接進主機名稱來源；MAC 照 MAC 來源優先序；IP 比對 IPAM（可選擇自動建立，預設關閉）；主機的網卡與虛擬交換器建成該主機既有裝置的連接埠。所有主機都讀到才刪除不再出現的 VM，客體名稱不知道時既不回報也不清掉。「測試」逐台檢查 WinRM 與 Hyper-V／VMM 模組；同步走背景作業，也跟著排程跑。尚未經實機驗證（開發時沒有 Hyper-V／SCVMM 可測）：欄位對不上時會是空的，而不是同步失敗。虛擬機多一欄作業系統（AI 工具也有），IP 變更評估涵蓋 Hyper-V 主機位址。不需要新套件；伺服器要能連到各主機或 VMM 伺服器的 TCP 5985 或 5986。
- 對外開放服務清單新增「服務」欄，說明每個埠上跑的是什麼、有多確定：「已確認」來自對內部位址與內部埠的 IP 探測（服務自己報出的 banner、產品、網頁標題、憑證；只採位址換手之後的探測，nmap 只靠埠號表猜的不算）；「依名稱」來自規則名稱、說明、主機名稱、FQDN；「依埠號推測」是該埠號與協定的常見用途。滑過看依據。只有前兩層才算管理介面或敏感服務，只有埠號推測的標成未確認；實際探測到敏感服務但名稱寫的是別的（例如規則叫 Jitsi，實際回應的是 SSH）會標「名稱與實際不符」。AI 分析拿到證據等級，依埠號推測的不可以列為主要風險；匯出包含這一欄，AI 工具也回傳。
- 對外開放服務清單的外部 DNS 解析（migration 0221）。「管理 → 系統設定」新增「DNS 解析器」卡片：
  - 外部解析器，最多 10 台，每台有測試按鈕；
  - 要查的對外網域：只有這些網域底下的名稱會送出去查，內部名稱送去公共解析器等於洩漏內部架構；
  - 我方公網網段、同時直接問各網域權威伺服器（不經快取）、查詢間隔、變動時通知。
  「對外開放服務」的 FQDN 頁籤在內部 IP 旁顯示：外部查到的位址、那個位址屬於哪台防火牆或哪段公網網段，以及外部狀態：一致、外部查不到、指向非我方 IP（CDN，或懸空記錄，有子網域被接管的風險）、答案不一致（解析器之間或與權威伺服器不同）、到我方但沒有轉發、查詢失敗。滑過看各解析器的答案與 CNAME 鏈；有外部狀態篩選與「立即查詢外部 DNS」（管理員，背景作業），匯出也帶這些欄位。由同步排程照間隔自動查；公網解析變動會記錄（保留 90 天）並發「外部 DNS 解析變動」通知，附連結開到該頁籤。為了判斷公網 IP 是誰的，OPNsense、pfSense、FortiGate、MikroTik、LibreNMS、SNMP 現在會儲存設備自己的介面位址（以前只拿來當上線證據），刪除整合時一併清掉。伺服器要能對外連 UDP/TCP 53；不需要新套件。
- 對外開放服務清單（管理 → 對外開放服務）：可匯出 PDF、HTML、Word、OpenDocument 文件、Excel、OpenDocument 試算表、CSV（目前頁籤）、Markdown、JSON，內容是篩選後的列、目前顯示的欄位、FQDN 檢視與篩選條件；IP 表格超過 8 欄時報告改用橫式。新增「AI 分析」按鈕，分析畫面上的列：統計由系統計算（各防火牆開口數、管理埠對外、未登錄目標、目標已離線仍開著、沒有 Wazuh 代理的主機、設備類型），模型只寫摘要、風險、建議與資料限制，邊寫邊顯示（SSE＋保活，反向代理 30 秒沒資料就會切斷）。管理埠／敏感服務要協定也對才算（UDP 10000 是 Jitsi Videobridge，不是 TCP 10000 的 Webmin），並告訴模型依埠號推測的服務只是推測、規則名稱或主機名稱說的才算數。主機名稱與規則名稱當不可信文字定界；分析會留稽核，也可以一起匯出。「單位／網段」欄預設不顯示。
- 報告（PDF、Word、OpenDocument、HTML）支援 A4 橫式，給欄位多的表格用。
- 儀表板「近 14 日 稽核 / IP 異動 趨勢」可以排除選定的子網路、DHCP 範圍內的位址（各整合同步來的集區與子網路手動設定的 DHCP 範圍）以及異動類型（上線／離線、MAC、主機名稱、作業系統與設備類型、人工修改、新增與刪除），真正在意的變化不會被 DHCP 用戶端上線離線淹掉。設定在卡片內容最上方，跟著帳號存（migration 0219），圖例旁標出排除了什麼。

### 變更
- 戰情室設定：播放清單改成跟「主機名稱來源順序」一樣可以拖拉排序，每個主題一個開關；照這個順序播，電視上的編號與數字鍵也跟著這個順序（01＝第一個播的）。升級多了新主題時插在預設順序的前一個主題後面，不會把自訂順序重排回預設。
- 戰情室：同主題換資料頁時，只有會分頁的那一區（待處理異常、子網路方格、叢集、掃描代理、DNS/DHCP/憑證）換掉並播動畫，方向跟上下鍵一致；標題、指標與其他區塊不動。右下的換頁箭頭改成上下。按鍵提示常駐，改成鍵盤圖示加「H」，只用 H 開按鍵說明。電視上的按鍵說明與戰情室設定頁的按鍵表改為同一份清單（補上 H、Home、Esc），有測試檢查「列出來的鍵都有作用、有作用的鍵都有列出來」。暫停時目前這頁照樣定時更新（至少每 30 秒），頁首「資料 HH:MM」不會停住。DHCP 集區卡片的標題跟子網路卡片一樣用子網路名稱，下方寫「DHCP 集區 · 伺服器」。可配置位址改成深灰，原本的淺灰跟已配置的黃綠太接近。英文與日文標籤改短（例如 High-use subnets、Certs due in 30d、DNS, DHCP, certs），長標題縮小一級、頁尾收緊，標籤最多兩行。虛擬化叢集改稱節點。採集頁列出所有整合來源，最多兩排（有狀況的在前，正常的只顯示圓點與名稱，兩排放不下才顯示「另 N 個」）。
- IP 拓樸圖依子網路的版面（「只看子網路」與「自動（混合）」的子網路框）：每個子網路的成員收攏在子網路節點周圍（框內排成格子），子網路與子網路之間才拉開，不再整張用力導向攤開。框不再重疊；跨多個網段的設備放在所連網段的上方；VPN 端點排在面向對方網段的一側；只有看得到的設備佔位置（切換圖例類別會重排）。
- 本機帳號的 Email 改成選用（例如給電視用的帳號）；有填就要是 email 格式（`422 user_email_invalid`），也可以清空。用 email 登入只在輸入的名稱含 @ 時才比對，空的 email 不會被比中。LDAP 目錄沒有 email 的使用者不再自動塞假的「帳號@ldap.local」；舊資料裡的這種地址與空白地址寄信時略過。
- 戰情室拓樸只畫網路設備（防火牆、路由器、交換器、AP）；伺服器等終端改成算在所接的交換器上（側欄「接的終端」），不再畫出來；側欄連線最多列四條，其餘顯示「還有 N 條」。看不到的數值顯示「無權限」而不是一條橫線，指標名稱平均換行、不會只剩一個字在第二行，戰情室文字的斜線改半形。
- IP 拓樸圖「以交換器為中心」改成分層畫法：路由器與防火牆在最上面、交換器排成一排並畫出彼此的骨幹（標埠號），每台交換器下面是自己的「接入群組」框，放在它上面學到的主機，交換器只拉一條線到群組，不再每台主機各拉一條；查不出接在哪台交換器的放在「接入位置未確認」。同一台在兩台交換器都被學到時只歸一個群組（先看哪個埠上只有它，再看埠上 MAC 少的那邊），另一條標成待確認，不當成雙接；交換器、路由器、防火牆在別台交換器的埠上被學到時畫成上聯，不當成主機。接入線的埠號在點選裝置後才顯示（或勾「顯示全部接入連線」）；右側資訊欄顯示接入交換器、觀察連接埠、關係依據與可信度（「埠上只有這台」或「待交叉確認」），並可查看 MAC 歷程。節點改成白底卡片加類型圖示、名稱放在下方（最多兩行；同名的補 IP 或「同名 1/2」），顏色不再被誤認成狀態。VPN 從整張圖的外側繞，不再斜穿網段框。圖例只列這張圖用到的四種線（鄰居回報、FDB 推導、待確認、VPN 隧道）。SVG 與 draw.io 匯出畫出一樣的框、卡片與線。拓樸資料的節點多帶主要 IP 的 MAC。
- LLM 輸出上限改成跟著 LLM 設定自動計算，不再寫死：每個 AI 功能（IP 變更評估、AI 巡檢、IP 探測鑑識卡、防火牆規則異動解讀、IP 調查、對外開放服務分析）的上限＝實際使用的上下文長度（判讀或巡檢模型自己的 num_ctx，沒設就用對話模型的）－ 提示詞估計，另有一個很高的防呆上限防止模型卡在重複迴圈。以前各功能各寫一個數字（800 到 6,000 token），換了大上下文的模型也用不到，IP 變更評估的逐項解釋還因為 2,000 token 被切斷、退回範本摘要。回覆碰到上限會標出來：文字判讀在最後註明被截斷，IP 變更評估改成請模型精簡後重寫，不再說是格式錯誤。AI 巡檢切批時也先預留回覆的空間。
- IP 變更評估頁：證據表的時間與時效欄不換行，物件欄吃剩下的寬度；「這次分析用到的來源」改成一個來源一枚，標種類與新鮮度圓點（過期、失敗特別標出）；待辦與復原的階段區塊拿掉左側色條；摘要改成「需覆核 41，其中需變更 40 項」，不再兩個數字並排像是兩群；關係圖的版面切換與旁邊的按鈕同高（全站 small 的單選按鈕組與 small 按鈕一樣是 34px）。
- 選單「戰情室」右邊加上開新視窗的圖示（它會另開分頁）。
- 刪除 `deploy/systemd/jt-ipam-worker.service`：它指向不存在的 Celery 程式，安裝腳本也從來不安裝它。
- 用詞：「最後看到」改為「最後出現」、「接在哪裡（交換器 MAC 表）」改為「連接位置（交換器 MAC 表）」（繁體中文畫面與文件）。
- Hyper-V 使用 Kerberos 時，「KDC has no support for encryption type」改成說明怎麼處理：通常是帳號只有舊的 RC4 金鑰而網域控制站已停用 RC4，請改一次帳號密碼（或改用新的服務帳號）並啟用 AES；領域看起來是 NetBIOS 名稱（填 CORP 而不是 CORP.EXAMPLE）時一併點出。
- IP 探測頁：剛登入就直接開啟時，歷次探測不會再是空白（帳號資料到了之後頁面沒有重新載入）。
- 表格：勾選欄整格都可以點來勾選，點到勾選框旁邊不再被當成點整列（以前會跳進那個 IP 的頁面）。系統設定：並排的欄位（Log 伺服器主機與埠、協定與格式…）跟其他欄位一樣留間距，標籤不再緊貼上一列的輸入框。
- 各主控台（SSH、RDP、VNC、SFTP、RustDesk 畫面與檔案、BMC、noVNC）的連線卡片在淺色與深色主題都有明顯的陰影，比照登入卡片；原本只有一般卡片那層淡陰影，看不出浮在頁面上。
- 「同一台主機多張網卡（ARP flux）」改為參考資訊：這是 Linux 預設行為，不是故障。預設不再發通知（可以在通知設定自己打開），舊的「異常偵測」總開關也不會把它帶開；頁籤說明也這樣寫。已經存過通知設定的站台維持原本的選擇。
- 主題選單的項目加上圖示（淺色是太陽、深色是月亮、自動是電腦），選「自動」時主題按鈕也顯示電腦圖示。儀表板趨勢卡片的「設定」按鈕改成有框，跟機櫃卡片一樣。
- 異常偵測與 MAC 歷程：上線燈那一欄的標題從「上線狀態」改成「狀態」（日文改成「状態」）。
- 送到 Zulip、Slack、Teams、Telegram、Nextcloud Talk 的通知更好讀：標題前一個代表類型的 emoji（🚨 嚴重，例如權杖疑似被盜用、憑證已過期；⚠️ 警告；ℹ️ 一般；✅ 恢復；📝 IP 申請；📋 變更評估送審；⏰ 提醒；🧪 測試），內容是一般段落，多件事用條列，最後一行「前往檢視」（Slack、Teams 是按鈕）；不再每則重複時間與主機名稱（聊天軟體本來就有時間）。一次異常偵測只發一則，每一類一列：類別名稱就是連結、開到該分類，後面接數量與幾筆實例（IP、MAC）；Email 也一樣。Slack 用 Block Kit，Teams（Workflows）是有底色標題的卡片，Telegram 用 HTML 格式。各管道的「寄出測試」會送出這個版面的範例。通用 Webhook 的標題維持原樣，多 `severity` 與 `items` 欄位。
- 右下角的背景作業面板四周加上陰影，從頁面上浮出來（原本寫的陰影一直被淺色主題的卡片樣式蓋掉）。
- 全站頁籤看得出可以切換：頁籤列下方有細線（深色主題是淡底色條），每個頁籤是圓角按鈕、滑過有底色，選中的加粗、加底色、底線加粗（以前只是一排字，常被忽略）。
- 裝置頁：只有這台設了 SNMP 收集目標才顯示 SNMP 卡片（新增到「管理 → 外部系統整合 → SNMP」）；卡片標題高度與上下間距跟其他卡片一致，狀態標籤加框線。
- 登入卡片加陰影，從背景浮出來。
- 送到 Telegram、Slack、Teams、Nextcloud Talk、Zulip、通用 Webhook 與 Email 的通知加上「前往檢視」連結（用 APP_PUBLIC_URL 組成完整網址）：異常偵測直接開到對應的頁籤、IP 申請開到那一筆、憑證告警開到憑證頁等。Slack、Zulip 是可點的連結，Teams 卡片多一顆按鈕，Telegram、Nextcloud Talk、Email 附完整網址，通用 Webhook 的 JSON 多一個 `url` 欄位（有對應頁面時才帶）。守門測試要求每個外部或 Email 通知都帶連結。
- 通知發送設定：每個管道的設定改成兩欄、用滿卡片寬度（以前鎖在 640px，右半邊整片空著）；提示、啟用開關、按鈕列橫跨整列，Port 與 TLS（以及 Zulip 的頻道與主題）並排在同一欄，窄螢幕回到單欄。「寄出測試」按鈕加上圖示。

### 修正
- 防火牆規則異動（migration 0226）：OPNsense 升級韌體後，規則 API 連防火牆自己產生的規則（anti-lockout、預設拒絕、IPv6 RFC 4890、CrowdSec 與 sshlockout 封鎖表、bogon 與私有網段阻擋，`is_automatic`）一起回傳，被報成「新增 28 條」（10-22 一台防火牆）。這些規則升級前就在作用。現在這種規則另外記錄（`diff.auto`），規則異動頁收成一行可展開的「系統自動規則」、不需確認，也不發通知；既有快照由 migration 重新歸類。替舊資料補上系統規則標記不算異動。
- 整合狀態（戰情室採集頁、共用清單）：RustDesk 與 ISOinsight 永遠顯示「尚未同步」，因為它們記的是代理最後回報、最後完整抓取，不是 last_sync_at。新增測試要求每種整合都要有看得出最後成功的欄位。
- 戰情室異常時序（migration 0225）：開始記錄的那一刻，所有既有的異常都在那一格畫成「新出現」，也算進「6 小時內新出現」（升級後一次 149 筆）。第一次記錄時就已經存在的現在會標記起來：畫成持續中、不算新出現，清單寫「觀測開始前」而不是假的首次出現時間，註腳也會說明。既有資料由 migration 修正。
- 戰情室資產頁：監控覆蓋右邊的數字（「47 / 72」）被裁掉；方格改成兩排，數字加上千分位。
- 戰情室開啟「降低動畫」時，換主題後畫面變成空白（轉場一直沒結束）。
- 新增使用者對話框：正式版的 Email 欄位顯示不出來（提示文字裡的 @ 讓翻譯解析失敗）；新增測試擋下翻譯字串裡未跳脫的 @ 與 |。
- IP 變更評估規則第 5 版（拿一份正式評估逐筆稽核後修正）：經 CNAME（可以好幾層、遇到迴圈會停）指到舊位址的別名現在會列出來、提醒改完要一起驗證，不再不分青紅皂白寫「沒有儲存 CNAME」（只有來源一筆 CNAME 都沒有時才寫）；Proxmox LXC 容器的位址寫在設定裡（net0 ip=…），改成「需變更」（要在平台上改，例如 pct set），QEMU 虛擬機的位址來自 guest agent 則維持僅參考；沒有綁固定位址的 Wazuh 代理改成僅供參考、不算需覆核（用 registerIP 綁固定位址的仍要覆核）；OCS、RustDesk 與虛擬機的證據帶上來源與實際時效，不再顯示「未知」；同一個比對群組裡不回報真實 TTL 的 DNS 伺服器合併成一筆缺口；「DHCP 租約到期時間沒有儲存」只在有租約相關的發現時才列；NAT 與防火牆規則的名稱帶上防火牆、介面與埠，好幾條都叫「Reverse Proxy」也分得出來；「無法以位址判定的物件」寫出是哪個物件與成員範例，新位址「沒有 IP 記錄」先說明衝突檢查已經做過。要看新結果請重新分析。
- LDAP／AD：Bind DN、搜尋起點、管理員群組 DN 與使用者篩選條件裡的空白（例如從 AD 工具複製的 `CN=svc, CN=Users, DC=corp, DC=example`）讓用帳密測試失敗並出現「character ' ' not allowed in attribute type」；現在存檔時與使用時都會整理，管理員群組比對不受空白與大小寫影響，值本身的空白保留。篩選條件沒有 `{username}` 時存檔就擋下（以前寫成 `{}` 會出現 IndexError）；AD 用 `(uid=…)` 找不到人時提示改用 sAMAccountName。不支援 Who am I 擴充操作的伺服器（Samba AD）測試連線不再失敗。已對 Samba AD 網域控制站與 OpenLDAP 實測。
- 很大的子網路（例如掃描範圍「自動」的 10.0.0.0/8）發現新設備太慢：背景探索每輪 1,024 個位址，/8 要約 57 天才繞一圈，新接在既有設備旁邊的印表機好幾個小時都沒被發現。現在已經有設備的 /24 裡其餘的位址會優先探索，每輪另外 1,024 個（最多涵蓋設備最多的 256 個 /24），新設備出現在既有設備附近時，通常幾輪內就會被發現。需要掃描代理 1.20.0（代理會自動更新）；舊代理維持原本的行為。
- 自動配發會跳過用途為「保留」或「DHCP」的位址範圍（GitHub issue #56）：「配發下一個可用 IP」、IP 申請核准、phpIPAM 相容 API 的下一個可用位址、AI 工具 `find_free_ips`，以前會把這類範圍裡還沒有記錄的位址配出去（例如保留給 Kubernetes MetalLB 的 VIP，或 DHCP 集區裡配成固定 IP 之後跟租約衝突）。用途「其他」只是標註，照常可以配。手動新增落在這類範圍裡的位址不會擋，但表單會警告落在哪個範圍。自動收錄（掃描代理、ARP）不變：範圍裡真的有設備在用，照樣建記錄。
- Markdown 匯出的表格儲存格先跳脫反斜線再跳脫直線（CodeQL #54）：內容含 `\|` 時，以前直線會變回欄位分隔、整列錯位。IP 變更評估的匯出也一起修正。
- 儀表板：趨勢卡片的「設定」一打開就出現「page_size：不可大於 500」（向子網路清單一次要 1000 筆）。另加守門測試，檢查所有子網路清單的請求都不超過 API 上限。
- 雙網卡主機即使兩個位址沒連到同一台裝置、也不是虛擬化整合認得的 VM（實體伺服器、沒連裝置的 VM），也認得出是同一台：另一個 MAC 登記在另一個子網路的位址、而且同一段時間也在那裡回應時，列在「同一台主機多張網卡（ARP flux）」而不是 IP 衝突。那個位址這段時間沒出現（可能是那台機器搬過來搶了這個 IP）則仍算衝突。
- 相依套件：aiohttp 至少 3.14.4（3.14.3 有 3 個 CVE）、mcp 至少 2.2.0（2.1.1 有 CVE-2026-59951）。下限寫在 pyproject，升級時會自動換掉舊版，不需要手動處理。
- 雙網卡主機的 IP 記錄不再在兩張網卡的 MAC 之間來回換。兩個子網路在同一個二層時，Linux 預設用任一張網卡回答本機任何位址的 ARP（ARP flux），掃描代理或防火牆看到哪張就記哪張；有個位址 30 天換了 91 次 MAC，把 IP 異動記錄和「裝置關聯可能過期」洗版。現在新的 MAC 登記在另一個子網路的位址上、目前的 MAC 只屬於這個位址、而且 24 小時內還在這裡看到時，就不換；真的換網卡或搬 VLAN（舊的 MAC 一天沒出現）照常換，已經被寫錯的記錄看到自己的 MAC 就會換回來。
- 「裝置關聯可能過期」不再列出目前 MAC 仍是該裝置自己網卡的位址（關聯當時的 MAC、該裝置其他位址的 MAC、裝置的埠）。
- IP 衝突與「同一台主機多張網卡」改照偵測範圍，跟其他類別一樣；IPAM 沒登記的位址落在有納入的子網路內才算。以前只勾三個子網路，還是會列出 Docker 172.17.0.0/16 這類各主機自己的網段。
- 「子網段混在同一個二層」：ARP 例子改成小表格（位址、回應的 MAC、這個 MAC 屬於），交換器 MAC 表例子依交換器與 VLAN 分組、再依子網段與埠排列，不再是一長串句子；同一筆被兩個來源回報只列一次，儲存格靠上對齊。
- 對外曝險頁籤：拿掉沒翻譯的「存活狀態」欄（原始的 online／offline），旁邊的狀態燈就是同一件事。
- LibreNMS：down 的設備（不只停用的）不再提供 ARP 與 MAC 表。LibreNMS 會一直回傳最後一次輪詢到的 ARP 與 MAC 表，每次同步都被當成剛看到，所以一台 down 了好幾週的主機（這次是重灌後換了位址）仍然「看得到」位址，造成 IP 衝突誤判、舊位址還有 ARP。既有的記錄讓它自然過期；設備恢復 up 後下一次同步照常收。
- IP 詳細頁：同一個 MAC 在另一個位址上線時，以前一律建議「上線狀態跟著設備」，即使機器只是換了位址（例如重灌後換 IP）；照做的話舊位址會一直顯示上線。現在若這個位址最後一次出現的時間，大約就是那個 MAC 開始出現在另一個位址的時候，頁面改說「看起來是機器換了位址」並列出兩個時間，建議釋放或刪除舊的登記。同 MAC 位址 API 多回 `mac_since`（這個 MAC 最早出現在那個位址的時間）。
- 異常偵測有三種 IP 衝突是誤判：
  - 同一個子網路上有兩張網卡、IP 又沒連到裝置的 Proxmox VM，會被當成兩台機器搶同一個 IP。現在同一台 VM 的網卡（取自 Proxmox 整合的 VM 網卡）算同一台主機，列在「同一台主機多張網卡（ARP flux）」並寫出網卡名稱。
  - 多台主機各自的 Docker 預設橋接網路（172.17.0.0/16、br-…）會回應同一個位址。IPAM 沒有這個位址的子網路、每個 MAC 都只有一個來源、而且來源互不重疊時，視為各台主機自己的網路，不再算衝突。同一台主機回報、前一個 MAC 消失之後才出現新的（容器重建拿到新的隨機 MAC）也一樣。
  - 某台主機還留著舊的 ARP 記錄（IP 指向一台已經換到別的位址、而且在那裡登記為上線的機器），其他來源對目前的 MAC 意見一致時，標成「過期快取」，不再算第二台機器。
- LDAP/AD：「用帳密測試」（以及登入）在搜尋使用者或以使用者 bind 失敗時回 Internal Server Error，這兩段的錯誤從來沒有被轉換。現在每一種 LDAP 失敗都回看得懂的錯誤並附原文，預期外的錯誤記下完整追蹤。加密連 Active Directory 實際可用：
  - 新增「CA 憑證」欄位，貼上簽發網域控制站憑證的企業內部 CA（PEM，可以多張；畫面顯示目前信任哪些 CA）；
  - 「允許較弱的憑證金鑰」（預設關）接受 RSA 1024 位元的網域控制站憑證（OpenSSL 預設拒絕：EE certificate key too weak），憑證鏈與名稱照樣驗證；
  - 憑證含有該 IP 時可以用 IP 連線（Python 3.12 拿掉了 ldap3 依賴的比對，IP SAN 永遠比不上）；
  - 錯誤訊息直接說怎麼修：金鑰太短、不信任 CA、名稱與憑證不符；
  - LDAP 連線不再跟著轉介去連別台主機（那會繞過出站位址檢查）。
- Zulip 通知設定寫的是「串流 (Stream)」；Zulip 9.0 起已改名為頻道（channel），欄位與說明改用「頻道」（送出時 API 仍用 type "stream"，新舊版 Zulip 都接受）。
- IP 的 OS 在優先來源寫的是對照表不認得的發行版時顯示「未知」（例如一台桌機，Wazuh 回報「Bazzite」，LibreNMS 明明說 linux）。現在認得常見發行版（Bazzite、Kinoite、Silverblue、Arch、Manjaro、Mint、Pop!_OS、NixOS、Alpine、Kali、SteamOS 等），家族判不出來時改用其他來源判得出的；所有來源都判不出時，OS 欄顯示回報的原文，不再只寫「未知」。
- 表格寬度寫死在程式裡的頁面，加了欄位或打開更多欄之後，表格比欄位加總還窄（掃描代理頁加了 SNMP 欄之後）：固定在右側的操作欄蓋住最後幾欄，捲到最右也看不全。現在每張表格的捲動寬度至少是目前顯示欄位的寬度加總。
- 掃描代理安裝說明寫「免額外套件」，實際上安裝腳本會裝探測工具；現在列出會裝的工具（nmap、samba-common-bin、avahi-utils、snmp）與不想裝時怎麼跳過。
- DHCP 範圍與集區的「已用」把範圍裡所有 IP 記錄都算進去，已經離開的 DHCP 用戶端也算占用（外部 AI 實測 MCP 工具時回報：某個範圍顯示 51 個用掉 50 個、沒有可用位址，DHCP 伺服器自己只租出 31 個）。DHCP 範圍的「已用」現在只算使用中的位址：有租約、DHCP 固定分配、狀態為保留或隔離，或沒有確定離線（上線、狀態未知都照算）；離線又沒有租約、沒有固定分配的記錄改列為過期記錄。範圍清單會標出來（「過期 N」，提示怎麼清理），每個位址都有記錄但有過期記錄時顯示「沒有空白位址」而不是「已滿」；API 與 AI 工具 get_subnet_detail 多回 free、records、stale；「DHCP 集區快滿了」告警用同一個算法，過期記錄不再觸發假告警。保留與其他用途的範圍仍然有記錄就算占用。
- 沒人輸入過的 MAC 一直被標成手動。2026-09-26 以前，IP 編輯表單每次存檔都把畫面上的 MAC 一起送出，後端就把它標成手動（優先序最高）：DHCP 位址當時是哪台就永遠停在哪台，之後租約、ARP、掃描都看到新的 MAC 也寫不進來。表單當時已修，舊資料沒清：migration 0220 依稽核記錄，把「MAC 只是原封不動被送出、從來沒有人真的輸入過」（新增時帶 MAC、改成另一個 MAC、舊格式的存檔、經 phpIPAM 相容 API 寫入都算輸入過）的標記改成來源未知（優先序最低，下一次觀測就會更新 MAC）。MAC 本身不動；沒有稽核記錄的維持手動。
- LibreNMS ARP 表裡的殘缺 MAC（只有第一個位元組，例如 c4:00:00:00:00:00）、全零、廣播位址以前照收成觀測，AI 讀到就說這個位址被一張假網卡占用。現在所有來源都不收、也不會寫進 IP 記錄，migration 0220 刪掉已經存下來的。

### 安全性
- LDAP 使用者篩選條件的空白整理不再使用遇到長串空白會變成平方級耗時的正規表示式（CodeQL #55，py/polynomial-redos）；存檔時篩選條件另外限制在 1024 個字元以內。
- 相依套件寫下限，既有站台升級時就會換掉：Pillow 13.0.0（12.3.0 有 8 個 CVE，由 fpdf2 帶進來）、certifi 2026.10.19（PYSEC-2026-4320）。前端：follow-redirects 1.16.1（axios 帶進來的，兩則公告）與 Vite 6.4.4（三則公告，只用在建置），以 pnpm overrides 固定。

## [1.0.12] - 2026-10-15

### 新增
- 掃描代理的 SNMP 收集（客戶回報：掃描代理隔著路由器掃另一個網段，ping 得到卻沒有 MAC，現場也沒有 LibreNMS）。負責網路設備所在子網路的掃描代理改以唯讀 SNMP 讀取設備，比對與寫入全在伺服器（migration 0217、代理 1.19.0）。
  - 憑證集中管理：v2c 社群字串（允許，但在網路上是明文）或 SNMPv3：安全等級 authPriv 或 authNoPriv（不開放 noAuthNoPriv）、認證 MD5、SHA、SHA-224、SHA-256、SHA-384、SHA-512，加密 DES、AES-128、AES-192、AES-256，另有逾時與重試。機密加密儲存、不回傳（欄位留空＝不變）；最多一組預設憑證；可以限定給某個單位；使用中的憑證不能刪，會列出用它的裝置。
  - 裝置清單可以一次指派多台（勾選後的「指派 SNMP 收集」）：沒有收集目標的裝置新建，收集項目依裝置類型（勾「自訂」才照勾的）；已有的換成這組憑證；憑證不能用在那台裝置時逐台列出原因。
  - 收集目標就是既有的裝置（一台一筆）：憑證、收集項目（ARP、MAC 表、LLDP/CDP 鄰居、介面）、連接埠（161）與收集者：自動（裝置主要 IP 或管理位址覆寫所在子網路的負責掃描代理）、指定代理、或伺服器上的本機代理。判定不出收集者時（沒有主要 IP、不在任何子網路、子網路沒有指派代理、重疊網段由不同代理負責、代理停用、代理太舊或沒裝 net-snmp 工具）目標上直接寫出原因。裝置可以批次指派憑證，子網路的閘道 IP 也可以直接變成收集目標（沒有裝置就替它建一台）。
  - 代理只讀指派給它的設備、只用伺服器下發的憑證：憑證只放記憶體，經由暫存目錄裡 0600 的 snmp.conf 交給 net-snmp，不放命令列，每個指令跑完就刪。只讀寫死的唯讀 OID 清單：system 群組、IF-MIB、IP-MIB 鄰居表（ipNetToPhysicalTable 含狀態，沒有時用 ipNetToMediaTable）與位址表、Q-BRIDGE/BRIDGE-MIB MAC 表（Cisco 依 community@vlan 或 SNMPv3 context vlan-N 逐個 VLAN 讀，只讀存在的 VLAN）、LLDP-MIB 與 CISCO-CDP-MIB。一次一台、walk 之間喘息、GETBULK 每批不多、每個 walk 與每台設備都有時間上限，也有列數上限。各區段照自己的間隔，與掃描週期分開：ARP 每 5 分鐘、MAC 表每 15 分鐘、鄰居與介面每 60 分鐘（可調整，有下限）。
  - ARP 補既有 IP 記錄的 MAC（MAC 來源「SNMP」，跟防火牆的 ARP 表同一級；同一個位址在好幾個重疊子網路都有時不寫）。設備標成 reachable 的項目算上線證據（「ARP（SNMP，reachable）」，會過期、預設採信，以前存過上線來源設定的站台也會自動加入）；沒有狀態或時間的項目只補 MAC（「ARP（SNMP）」，不會過期）。啟用中介面上的介面位址算「設備介面位址（SNMP）」。選用（預設關）：依 ARP 建立 IPAM 沒有的位址，把關與 LibreNMS 依 ARP 自動建立相同；reachable 的項目不必再有 MAC 表佐證。
  - MAC 表跟 LibreNMS、MikroTik 的列一起用在交換器位置、拓樸、MAC 歷程與跨網段異常；MAC 漂移偵測也改成連記在 jt-ipam 裝置上的 MAC 表列（MikroTik 與 SNMP）一起看，不再只看 LibreNMS 的列；LLDP/CDP 鄰居在拓樸畫成交換器之間的連線；介面寫進裝置的連接埠。舊資料只在該區段完整讀到時才清，部分失敗會保留。
  - 測試（一台設備、最多五組憑證：sysName、sysDescr、sysObjectID、sysUpTime，以及每個項目有沒有回應、有幾列）與立即收集都走代理的工作通道；工作記錄只存 id，解密後的憑證只在被指派的代理領取工作時才交給它。每次收集、測試與手動執行都留記錄（14 天、每個目標最多 300 筆）；憑證與收集目標的異動、測試、手動執行都有稽核，不含任何機密。
  - REST API 在 /api/v1/snmp（限 admin），詳見 API 手冊；網頁上在「管理 → 外部系統整合 → SNMP」，分收集目標（測試、立即收集、記錄、編輯、刪除）、憑證、收集記錄三個頁籤；有收集目標的裝置頁會顯示 SNMP 區塊，子網路頁可以一鍵對閘道啟用收集，掃描代理頁顯示每台代理的 SNMP 能力與收集目標數。所有入口用的是同一個收集目標與憑證對話框。
  - 安裝：代理安裝腳本會安裝 net-snmp 用戶端工具（apt 是 snmp、dnf 是 net-snmp-utils、apk 是 net-snmp-tools）；jt-ipam.sh 的 install 與 upgrade 會替本機代理裝 snmp（升級裝不起來只會警告），版本資訊頁也會列出。既有的遠端代理不會被改動（代理自我更新只換程式、不裝系統套件）：要用 SNMP 收集，請在那台代理主機手動安裝一次（Debian/Ubuntu：`sudo apt install snmp`，掃描代理頁的相依套件對話框有各發行版的指令），代理下一輪回報就會變成可用；沒裝前就只是沒有 SNMP 能力。
- 不回應探測的閘道：一台路由器接好幾個 LAN 時，每個 LAN 的閘道是路由器自己的介面位址，常不回 ping，明明在用卻顯示紅燈（客戶回報）。
  - 整合回報的設備介面位址成為新的上線來源「設備介面位址」：OPNsense、pfSense、FortiGate、MikroTik、LibreNMS 每輪讀取啟用中的介面，對得到的 IP 記錄在整合有回應時算在線（整合不再回應就過期）。
  - IP 可以勾「上線狀態跟著所屬設備」：同一台設備其他位址最新的會過期證據、或 LibreNMS 回報設備在線，就讓它在線，設備掛了一起變離線；勾了但沒掛設備時顯示灰色「使用中（不回應探測）」，不是紅燈（migration 0215）。
  - IP 詳細頁發現同一個 MAC 的另一個位址在線時會提示，一鍵套用並掛到同一台設備；燈號提示改成列出所有證據來源，包含防火牆、設備介面與同設備的證據。
  - 以前存過上線來源設定的站台，會自動採信這兩個新來源（都會過期）；當初取消勾選的照舊不勾。
- AI 對話能回答「在哪裡」：新工具 find_ui_location 查某個功能、頁面、頁籤、設定、表單欄位、選項、按鈕或表格欄位在網頁的哪裡，用使用者的介面語言回答，資料直接從前端原始碼解析（側欄選單含「進階」「管理」「外部系統整合」、右上角帳號選單、每一頁的頁籤與欄位、系統設定的自訂設定列）。搜到頁面名稱時會列出那一頁所有欄位，讓使用者用的詞對得上畫面上的名稱（問「申請日」，答電路的「開通日」）。管理員才看得到的頁面、要從清單點進去的詳細頁、設定了整合才出現的選單都會標明。提示詞要求 AI 回答這類問題、以及要說「系統沒有這個欄位」之前都要先查，不可自己編選單路徑。新頁面沒放進選單、不是詳細頁、也沒寫明為何不列時，測試會失敗。
- 系統診斷顯示容量用量：資料庫依功能分類畫成環圈分布圖並附圖例（IP 位址管理、異動與上線歷史、稽核、通知、DNS/DHCP、防火牆、ARP 與 MAC 表、機房與設備、整合、參考資料、AI、IP 變更評估、系統），列出最大的資料表，以及 jt-ipam 在主機上的目錄（備份、程式與套件，含 Python 套件、前端套件與建置檔、資料目錄、日誌）與磁碟剩餘空間。目錄大小有量測時間上限（時間到就標「約」），結果快取幾分鐘，按「重新檢查」重新量，而且不會讓其他檢查項目跟著等。每日備份的資料夾只有 root 讀得到，所以備份腳本會把整個備份目錄的大小寫進 last-run，頁面改用它並註明是哪一次備份記錄的。新增資料表沒有歸到功能分類時測試會失敗。

### 變更
- ISOinsight：新增來源時「允許同步的子網路」預設勾「全部子網路」：所選單位的所有子網路（沒選單位就是所有不屬於任何單位的子網路），之後新建的也自動納入。取消勾選就跟以前一樣自己挑。既有來源維持原本的清單，API 有帶 `scope_subnet_ids` 的照舊；沒帶清單時改成全部子網路，不再回錯誤。重疊網段無法唯一判定的租約仍列為未配對（migration 0216）。
- 系統診斷的「資料統計」改成一組一張卡片，數字靠右對齊，0 筆的淡化。

### 修正
- IP 狀態「準備退場」「隔離中」在 IP 表單與 API 都能選，存檔卻是伺服器錯誤：資料庫約束只允許原本的五種狀態。現在兩種都存得進去（migration 0218）。
- AI 工具沒回傳畫面上看得到的欄位，AI 就回答「沒有這個欄位」或拿不完整的資料作答。每支查詢工具都對照它的畫面檢查過：現在回傳表單與清單上的欄位（IP、子網路與位址範圍、裝置、區段、VLAN、VRF、地點、機櫃、客戶、IP 申請、掃描代理、六家防火牆與它們的規則、別名、NAT、VPN、DNS 伺服器／zone／紀錄、DHCP 範圍連同所屬集區與排除區間、憑證、ARP 與 MAC 表、拓樸節點、虛擬機、租戶、聯絡人、ASN、SSID、纜線兩端與完整路徑、配電盤／電源／插座、Wazuh、OCS 電腦、RustDesk、IP 變更評估），關聯資料給名稱而不是內部編號，清單附真正的總數與是否被截斷。依權限過濾的清單改成先過濾再截斷，受限帳號不會再拿到變短的清單；「N 天內到期的憑證」這類條件改成看全部憑證。說明寫了卻沒回傳（Wazuh CVE 數、RustDesk 主機名稱、纜線兩端）或少講的都已更正；多台裝置同名時列出候選，不再任挑一台。
- AI 對話有時什麼都沒回答，卻顯示「查詢步驟過多」，其實一支工具都沒叫。工具清單變長後，提示詞吃掉了 num_ctx 設定的 16,384 個 token 中的 16,231 個，模型沒有空間回答。工具說明已精簡（提示詞現在約 12,300 token），並加了測試限制工具清單的大小。回答空白時改為說明真正原因，模型有回報時會講出提示詞用掉幾個 token、上限多少，不再說成步驟過多；日文介面也改用日文說明。
- AI 的寫入工具改用跟網頁 API 相同的規則：核准 IP 申請照多關卡審核走，全部通過才配發；建立子網路會檢查重疊並放到上層子網路底下；建立裝置會檢查類型與機櫃 U 位；改 IP 主機名稱的方式跟網頁表單一樣，下一輪同步不會再蓋回舊名稱；同一個 IP 出現在多個重疊子網路時要指名子網路，不再任挑一筆。「這個 IP 接在哪個交換器埠」不再列出使用者看不到的交換器；主控台目標清單不再漏掉只開了 noVNC、BMC、RustDesk 或 SFTP 的 IP。網頁 API 本身建立 IP 時帶了單位卻沒存，已修正。
- AI 對話說電路沒有到期日：電路工具沒回傳編輯畫面上的開通日、合約到期、DNS 伺服器與租戶。現在回傳表單上每個欄位、合約剩幾天與總筆數。
- 頁面標題缺圖示：MAC 歷程、IP 異動記錄、通知、主機名稱來源優先序、IP 申請詳細補上圖示，跟其他頁一致；測試會檢查每一頁的第一張卡片。
- ISOinsight：來源有驗證 TLS 憑證時，「用 curl 自己測」會提示設備是自簽憑證要加 -k（或 --insecure）；產生的指令只在關閉驗證時才帶 -k。

## [1.0.11] - 2026-10-14

### 新增
- DNS 比對群組可以選比對哪些紀錄類型：預設照舊是 A、AAAA、PTR，每組可以另外勾 CNAME、MX、TXT、NS、SRV、CAA。以前拉取只存 A、AAAA、PTR，兩台 UCS 的別名（CNAME）不一樣也看不出來；現在加入比對群組的伺服器會連那組勾的類型一起存（沒分組的不變，DNS 與 IPAM 的一致性統計也照舊只算 A、AAAA、PTR）。UCS 另外會讀區域頂端（A、AAAA、NS、MX、TXT）、主機的 MX/TXT、SRV、TXT 紀錄與 NS 委派，別名／SRV／TXT／NS 讀不到時會留下紀錄，不再靜靜略過（migration 0214）。

### 修正
- DNS 比對群組表格：欄寬平均分配，名稱、狀態這些短欄佔著空間，比對類型與不比對的 zone 卻被操作欄蓋住。現在短欄依內容量寬度（從異常偵測頁抽出的共用工具，並考慮緊湊表格），剩下的空間給「不比對的 zone」；「發告警」預設隱藏（編輯對話框與欄位選單裡都還有）。
- DNS：區域頂端的名字（例如 AD 網域指向每台網域控制站）可能蓋掉主機名稱，或把位址的名字數推過「太多就不報」而整個沒有 DNS 名稱；現在只在那個位址沒有其他名字時才用它。
- ISOinsight：設備拒絕登入時回 HTTP 200、code 也是 "200"，只在 msg 寫 "Invalid User/Password"，測試連線卻說成 Token 欄位路徑沒設對、還叫人去改。現在訊息欄位寫的是登入失敗時就判成帳密被拒，測試結果寫出設備原文與排查方向。測試連線另外提供「用 curl 自己測」：依來源設定產生同樣的登入與讀租約指令（密碼是佔位字），登入失敗時自動展開，用來分辨是帳密錯還是送出的格式有問題。
- DHCP 伺服器已經加進整合，IP 清單上那台的紅色「非法 DHCP 伺服器」圖示還在。IP 清單只認 OPNsense、pfSense 是已知的 DHCP 伺服器，異常偵測卻認得十種整合，兩邊都漏了 MikroTik。現在 IP 清單、異常偵測、IP 調查共用一份判斷，涵蓋所有 DHCP 來源（Windows DHCP、Kea、ISC DHCP、Technitium、ISOinsight、MikroTik、OPNsense、pfSense、FortiGate、Palo Alto、Check Point），新增 DHCP 來源沒列進來時測試會失敗。整合的主機填名稱（例如 WinRM 用的 FQDN）時，用 IP 記錄上的主機名稱對應。提示會寫出是哪一種整合，IP 調查會寫出是哪個整合。經由 DHCP 中繼收到的回應，IP 清單也和異常偵測一樣不算。
- DNS 比對群組：新增群組時選了成員，「不比對的 zone」沒有東西可選，要先存檔再編輯才有。現在選單跟著表單上選的成員走（編輯時改了成員也會更新）。
- UCS：沒有 UDM REST API 的那台（Replica Directory Node，或當初沒裝的）拉取失敗時，錯誤訊息是一整段 Apache 的 404 網頁。現在會講出是沒有這個 API、怎麼安裝；回 403「Not in allowed groups」（手動裝上卻少了授權群組設定）時寫出要加哪個 UCR 設定；其他 HTTP 錯誤只顯示訊息或網頁標題，不再塞整段 JSON 或 HTML；選 UCS 當 DNS 伺服器時，說明會寫出怎麼安裝、怎麼允許帳號所在的群組、怎麼重啟服務。

## [1.0.10] - 2026-10-14

### 新增
- AI 設定：語意搜尋那一區會顯示索引需不需要重建、為什麼：還沒用目前的嵌入模型重建過、上次重建之後換過模型，或有幾筆有說明卻沒有向量。每次重建都會記下用的是哪個模型。API：`GET /api/v1/ai/index-status`。
- LibreNMS：可以指定 VLAN 同步寫進哪個 VLAN domain（GitHub issue #53）。以前固定寫進另一個叫「LibreNMS」的 domain，從 phpIPAM 搬到 default 的 VLAN 因此出現兩份，子網路也連不到帶這個 VLAN 的交換器。指定 domain 後，同一個編號沿用既有的那一筆、只補上裝置對應，已經取好的名稱不會被交換器上的名稱（例如 VLAN0010）蓋掉；勾「只對應既有 VLAN」就不會把交換器預設的 1002 到 1005 之類帶進來。不指定就跟以前一樣用專用的 domain。升級：migration 0211 加上這兩個設定，沒選 domain 之前行為不變。
- 異常偵測「裝置關聯可能過期」多一種依據：IP 關聯到一台網路設備，那台在 LibreNMS 已離線或停用，而位址上的 MAC 是別家廠牌的。有個位址關聯到一台早就停用的 UniFi 基地台，實際上是一台電視在用；關聯之後 MAC 從沒換過，原本的規則抓不到。新增「原因」欄說明是哪一種依據（同一個位址兩種都成立只列一筆）。只比網路設備類廠牌（Ubiquiti、Cisco、Juniper、Fortinet、MikroTik、Aruba、TP-Link、Synology、QNAP、Zyxel、Hikvision、Netgear、D-Link、Ruckus、Palo Alto），因為伺服器與 PC 的網卡常是 Intel、Broadcom、Realtek；LibreNMS 上還在線上的裝置、隨機（本地管理）MAC 與 VRRP 虛擬 MAC 都不比。
- 相依套件：multidict ≥ 6.9.1（6.7.1 有 CVE-2026-104874，經 geoip2、aiohttp 帶進來）。升級時會換掉有漏洞的版本。

### 修正
- LibreNMS：為 issue #53 新增的 VLAN domain 欄位沒有索引，刪除 VLAN domain 時會整表掃描整合設定（migration 0213）。
- 同一個 MAC 只是寫法不同（有沒有冒號、大小寫）被記成 MAC 變動。有個站台累積了上千筆：會出現在 IP 時間軸與 MAC 歷程，還讓「裝置關聯可能過期」把 MAC 從沒換過的位址列出來。現在不再記錄，升級時清掉既有的這種記錄（migration 0212）；真的換了 MAC 的記錄保留。
- 「裝置關聯可能過期」：上線狀態用位址文字對應而不是 IP 記錄，重疊網段時可能顯示到另一筆的狀態；「IP 內部編號」欄也一直是空的。
- IP 指示計：在圖例點「閒置」只看閒置時看不明顯：閒置格是透明底加虛線框，其他類型變淡後仍是淺色塊。現在被淡化的格子會變成灰階，被選中的閒置格改成實線框加底色。
- 選了維度不對的嵌入模型時，畫面顯示「Embedding dim mismatch ... (adjust EMBEDDING_DIM or migration vector(N))」，叫管理員去改設定檔；「檢查維度」也從來走不到它自己那句「模型回 N 維，資料庫需要 768 維」。現在改成三語的代碼化錯誤，檢查維度和重建失敗都看得懂。單筆建索引失敗時，舊的向量會清掉，不再留著對應上一段說明的向量。
- 各整合不再採用上游已停用或不在使用中的東西。有個位址被命名成一台在 LibreNMS 停用超過一年的 UniFi 基地台，實際上那個位址是電視在用。逐一盤點所有整合後修正：
  - LibreNMS：停止輪詢的裝置照樣列出（標示「LibreNMS 已停用」），但不再命名 IP、不算上線、不自動建 IP 或裝置，也不再提供 ARP、交換器 MAC 表、連接埠、VLAN、LLDP 鄰居。它們凍結的 ARP 與 MAC 表一併清掉：LibreNMS 不會清這些資料，以前每一輪都被當成剛看到，可能讓早就不在的位址顯示上線或被判成 IP 衝突。只是關閉告警的裝置照常採用；已經建好的裝置與 IP 關聯不動。
  - Zabbix：不監控的主機不再命名、關聯 IP，也不算上線；維護中且不收資料的主機不算上線。
  - Proxmox：範本不再跟 IP 關聯；關機的 VM 不再命名 IP、改 MAC 或自動建 IP，但保留它報過的名稱與主要 IP。ESXi：只有開機、不是範本的 VM 回報的 IP 才拿來建立或關聯。
  - Wazuh：斷線超過 30 天的代理不再代表它登記的 IP（主機名稱、OS）；斷線時間較短的照舊當成只是關機。
  - DHCP：Windows DHCP 停用的範圍、Technitium 停用的範圍、FortiGate 停用的伺服器、pfSense 與 OPNsense 沒啟用 DHCP 的介面，它們的保留與租約都不採用（發放範圍早就這樣）；Palo Alto、pfSense、OPNsense（含 Kea）、FortiGate 明確標示過期、釋放、拒絕的租約不算租約。
  - DNS 與防火牆物件：OPNsense Unbound 停用的 host override、AdGuard Home 停用的 rewrite、Windows DNS 暫停的 zone 不採用；OPNsense 停用的別名與 MikroTik 停用的位址清單項目不算成員。

## [1.0.9] - 2026-10-13

### 新增
- 全站搜尋設定（管理 → 系統設定 → 全站搜尋）：管理員可以決定要不要「隨打即找」（關掉時按 Enter 才搜尋）、要搜哪些類型、每個類型比對哪些欄位（例如 IP 的備註、裝置的序號），以及結果各組的排列順序。權限照舊，看不到的資料搜尋也看不到；AI 對話的搜尋工具不受影響。API：`GET`/`PUT /api/v1/system/search-settings`，搜尋結果多帶 `order`。
- 異常偵測匯出：整份報告可存成 PDF、Word（.docx）、OpenDocument（.odt）、HTML，內容是所有分類（先一張總覽：每個分類幾筆與一句話說明，再每個有資料的分類一張表）；表格可存成 Excel（.xlsx）與 OpenDocument 試算表（總覽一張＋每個分類一張）；目前的分類可存成 CSV。匯出照畫面：顯示中的欄位與順序、目前的篩選（報告會寫出篩選條件，筆數寫成「符合/全部」）。同一格有多個項目（MAC、IP、類型或 OS 變化）一項一行。PDF 跟其他報告一樣由伺服器排版；超過 PDF 上限（一張表 12 欄或 3,000 筆、全部 12,000 格）時畫面會說明，建議改用 Excel/ODS 或先篩選。HTML 報告是單一網頁、不連外，所有文字都經過跳脫。
- 全站搜尋可以用名稱找虛擬機（以前只有輸入純數字時比對 VMID）。有看得到的 IP 記錄的 VM 照舊開那個 IP 的頁面；沒有 IP 記錄的 VM 開虛擬化頁的 VM 頁籤並篩選出它（跟虛擬化頁一樣，需要全域讀取權限）。

### 變更
- 主控台引擎一律建議 guacd。系統設定頁以前只要這台沒裝 FreeRDP，就算選的是 guacd，也會用黃色警告顯示「缺 FreeRDP 套件」和安裝指令，有客戶因此切到 FreeRDP。現在只有真的選了 FreeRDP 又沒裝時才提示，而且是紅色錯誤並建議改回 guacd（安裝指令只給仍要用 FreeRDP 的人）。選了備用引擎（FreeRDP、aardwolf、VNC 的內建引擎）時會出現「改用 guacd（建議）」按鈕。引擎選單把 aardwolf 和 VNC 內建引擎標成「將淘汰」、FreeRDP 標成「需要額外套件」，主控台的錯誤訊息也改成建議 guacd，不再建議 FreeRDP。
- IP 指示計：點圖例只看那一類，其他格子與圖例變淡；再點一次（或按 Esc）恢復。鍵盤也能操作，選中的那一項有外框，看得出目前有篩選。圖例的色塊與文字也會跟著「格子大小」拉桿放大。
- IP 指示計：位址範圍（例如 DHCP 集區）的底線改成畫在格子裡，色塊在細分隔線與底線上方是平的，不再出現圓角（以前看起來像格子有兩個下緣）。
- 異常偵測：每個分類的說明改成一句話，按「詳細說明」才展開完整內容（這台瀏覽器會記住）。「偵測範圍」「排程」改成有框線的一般按鈕，不再是無框的文字按鈕。
- 防火牆規則異動：類型標籤與異動內容改排在同一個格線裡，描述很長換行時，每個標籤仍貼著它自己那一行（以前是兩個獨立的欄位，一換行就對不上）；每一行的文字起點照舊相同。這兩欄拿掉按了沒作用的排序箭頭。
- 子網路 IP 清單：「未納管」（看得到在用、但沒有登記）的位址文字變淡，跟已登記的分得出來；橘色「未納管」標籤與操作按鈕維持原色。刻意不用閒置列的灰底，因為那代表「空的、可以配發」。

### 修正
- 異常偵測：「忽略這個 IP」按鈕沒有圖示。視窗窄的時候操作欄只顯示圖示，這顆就變成一個空白的灰色塊。現在補上圖示，掃描代理負載面板的「移動」也一樣。全站桌面巡檢改成只要操作欄有按鈕沒圖示就失敗（當成連結用的文字按鈕除外）。
- AI 對話可能跑到最後只出現錯誤、沒有回答。問某個子網路的 DHCP 範圍時，`list_dhcp_ranges` 工具只要指定子網路就一定 SQL 失敗（拿文字欄位跟 CIDR 比），失敗的查詢讓資料庫交易停在「已中止」，同一段對話後面的工具全部跟著失敗，最後連存對話記錄都失敗，模型的回答被換成錯誤。現在每個工具在自己的 SAVEPOINT 裡執行，出錯只還原那一個工具；存對話記錄失敗時回答照樣顯示。`list_dhcp_ranges` 改用位址判斷範圍屬於哪個子網路（沒有 CIDR 的 pfSense 範圍也算得到）。
- AI 與 MCP 的工具參數在執行前先檢查：IP、MAC、CIDR、ID 格式不對，或參數名稱不認得，會回看得懂的錯誤，告訴模型是哪個參數、要什麼格式（以前是資料庫錯誤，會像上一條那樣讓整段對話中止）；數字和布林值寫成字串會自動轉換。子網路可以只給網路位址（「192.0.2.0」），會找包含它的最小子網路；重疊網段同時符合時列出候選，不亂猜。新增的測試把每個工具的每個參數都實際跑一次（管理員與受限帳號各一輪），另外抓到 `oui_search` 沒給首碼或名稱、`create_subnet` 閘道格式不對時，回的都不是看得懂的錯誤。
- 「下一個可用位址」可能給出剛釋放、還在冷卻期的位址：拿去新增 IP 會被擋下；而「配發下一個可用」、IP 申請核准、AI 工具的配發不經過那道檢查，會直接把它配出去，但外面的 DNS 快取或防火牆規則可能還指著上一台。現在下一個可用位址與位址範圍清單的「下一個可用」都會跳過冷卻中的位址（已解除或已到期的不算），跟一次找多個空位原本的做法一致。
- 全站搜尋漏掉包含查詢字的結果（GitHub issue #55）。每個類型最多 8 筆，原本只依相似度排序：主機名稱越長相似度越低，包含查詢字的 `svc11-frontend-docker` 輸給不含查詢字的短名稱，被 8 筆的上限擠掉，「完全符合優先」那一步再把相似的濾掉，5 筆只剩 3 筆。現在每個類型都先排真正包含查詢字的。裝置用說明或序號命中時，只要別的類型有完全符合的結果就整批消失（那兩欄不在結果的標題與副標裡）；現在由查詢本身標記是否命中，副標也會顯示命中的那一段。VPN 用對端命中時也一樣顯示。
- ISOinsight：登入成功（HTTP 200）但在設定的路徑取不到 Token 時，測試只說「設定的 Token 路徑沒有值」，看不出 Token 實際在哪裡（客戶照原廠說明設定 SessionID 遇到）。現在測試結果會列出登入回應的結構：只有欄位名稱與型別，字串只給長度，只有 code、msg 這類狀態欄位給值，Token 不會出現；照著就能設定正確的路徑，例如 result.Session。設定的路徑只差在大小寫、而同一層剛好只有一個同名欄位時照樣採用（並顯示實際欄位），Token 是整數也接受；仍然不會跨層級或用別的欄位名稱去猜。

## [1.0.8] - 2026-10-13

### 新增
- 位址換給另一台設備之後，上一台的資料不再留在位址上。位址的 MAC 換成另一台設備（不是 24 小時內換回剛用過的 MAC）時，記下目前這台從什麼時候開始用這個位址，並清掉從上一台得來的資料：OS 猜測、設備類型與型號、OCS 盤點，以及跟著設備走的來源回報的主機名稱（NetBIOS、mDNS、Wazuh、OCS、RustDesk）。原本有值的會在 IP 時間軸記一筆「變成未知」。整合（ARP）、手動編輯、MCP `update_ip` 工具與 phpIPAM 相容 API 改 MAC 都適用；定期偵測會替新設備再填回來。
- 讀取時不採用換手之前的資料：最後回報早於換手的 Wazuh 代理不再算是這個位址的代理（裝置頁、攻擊面、IP 研判、設備身分與自動設備類型）；OCS 與 RustDesk 要在換手之後看過才算 OS 來源；RustDesk 端點清單對最後上線早於換手的端點顯示「設備已更換」；指定給某個位址、在換手前存的帳密會標示「設備已更換」，SSH、SFTP、RDP、VNC、noVNC、BMC 主控台不再預設選它，RustDesk 協助登入也拒絕用這種密碼；換手前的 IP 探測結果會標示出來、不跟之後的結果比較，IP 調查也不採用；換手前的 AI 巡檢「略過」不再蓋掉這個位址的新發現。
- SSH 與 SFTP 主控台：主機金鑰跟記住的不同時（例如位址已經換給另一台設備，或對方重新安裝），錯誤訊息下方多了「清除記住的主機金鑰」。要有子網路的寫入權限（只有連線權限不足以決定要不要信任新金鑰），會寫進稽核記錄並附上舊金鑰的指紋，下次連線會先顯示新金鑰的指紋讓人核對再信任。API：`DELETE /api/v1/addresses/{id}/ssh/host-key`。
- 升級：migration 0209 新增換手時間欄位，從 MAC 異動記錄回推，較早的換手則從 ARP 歷史回推，再清掉早於換手的身分資料。我們的站台有 31 個位址設了換手時間，其中一台 Proxmox VM 因為之前用過這個位址的兩台 Apple 裝置而一直顯示 macOS。不需要另外設定。

### 變更
- 合規頁：答案查證一律用項目清單（只有一項也是），驗收案例欄加寬。官網的部署段落改用卡片排列。

### 修正
- DHCP 集區使用率與「DHCP 集區快用完」通知把排除區間切出來的每一段都當成一個集區。1.0.7 起範圍寫入前先扣掉排除區間，Windows DHCP 的 scope 100 到 230 排除 7 個單一位址就變成 8 段；Windows 從範圍開頭依序發放，第一段（100 到 160）被租滿就報「61/61（100%）」，看起來像範圍被縮小了，其實整個 scope 還有 50 個位址。現在各來源另外記下設定的範圍（會依排除區間切段的有 Windows DHCP、FortiGate、Technitium、Check Point），使用率以設定的範圍為單位計算：總數已扣掉排除的位址（上面的例子是 124，與 Windows 自己的統計相同），排除位址上的 IP 記錄不算已用，通知顯示整個範圍與排除了幾個位址。子網路的「位址範圍」清單也是同樣把各段列成好幾筆自動範圍（8 列、第一列「已滿」）；現在一個設定範圍一列，總數扣掉排除、顯示「排除 7」，下一個可用位址跳過排除的位址；IP 地圖仍然只在真正發放的位址畫底線。
- 「DHCP 集區快用完」在集區一直滿著的期間，每一輪同步都會再發一次（我們的站台同一個集區四週發了 23,892 則）：通知是用資料庫那一筆範圍來識別，而每個 DHCP 來源每次同步都會重寫自己的範圍。現在改用來源加上設定的範圍識別，滿著只通知一次，恢復之後再滿才會再通知。升級後仍然滿著的集區會再通知一次。
- 升級：migration 0210 新增設定範圍的欄位；各 DHCP 來源下一輪同步就會寫入，在那之前使用率照舊計算。
- 裝置頁的機櫃縮圖：U 編號 10 以上糊成一團。縮圖會把整座機櫃等比縮小（42U 大約 0.38 倍）、再把字放大補回來，但編號欄的寬度固定沒跟著補，兩位數擠不下就折成兩行、疊到下一格。現在編號欄跟著字一起補。
- OCS Inventory 增量同步：電腦換到別的位址後，舊位址仍留著它的 OCS 盤點。現在同一輪同步就會從舊位址清掉。
- 以 IP 對應 Proxmox VM（VM 連結、PVE 主控台）時，VM 網卡有已知的 MAC、卻都不是這個位址的 MAC，仍會被對上；現在不再對應，PVE 主控台改用 MAC 對應。
- IP 探測：探測期間沒有回應的主機被說成「nmap 執行失敗」。現在顯示「沒有回應」，並提示確認主機是否開機或被防火牆擋下（掃描代理 1.18.2，代理會自動更新）。

### 安全性
- 記住的 SSH 主機金鑰在內建 SSH 主控台引擎（預設）、跳板連線與 SSH 通道其實都沒有比對：程式傳了 `known_hosts=None` 再加嚴格比對的回呼，而 asyncssh 把 `None` 當成「不驗證主機金鑰」，回呼根本不會被呼叫，任何金鑰都會被接受。SFTP 主控台則完全不驗主機金鑰，帳密可能交給冒充目標的主機。現在全部只接受記住的那把金鑰（不符就在認證之前中止）；SFTP 跟 SSH 主控台共用同一把，沒有記住時比照 SSH 先顯示指紋讓人確認。guacd 的 SSH 引擎原本就有比對。新增守門測試禁止程式出現 `known_hosts=None`（只有 phpIPAM 單次搬移的金鑰是選填，標記為例外）。我們的站台 35 把記住的金鑰中 33 把與主機相符、2 台離線，升級後不會有人突然連不上。

## [1.0.7] - 2026-10-12

### 新增
- DNS 比對群組：內容應該一致的 DNS 伺服器（主從、AD 整合等，台數不限）在 DNS 頁放進同一組，也可以在伺服器表單選群組。jt-ipam 不會在伺服器之間同步紀錄，只在每台成員拉取完後比對已經拉回來的紀錄：有紀錄的 zone 只在部分成員上算一筆差異，其餘逐筆比 A、AAAA、PTR 紀錄正規化後的名稱、型別與值（大小寫、結尾點、相對名稱與 IPv6 寫法不再造成差異；TTL 不比）。不同軟體可以混搭（例如 Windows DNS 與 UCS）；Windows 與 Samba 登記方式不同的 AD 服務定位資料（`_msdcs`、`TrustAnchors`、`DomainDnsZones`、`ForestDnsZones`）不比對。Unbound（OPNsense）只存主機覆寫、不是完整的 zone，只能和 Unbound 同組，混在一起存檔時會擋下並說明原因。只複寫部分 zone、或某台另外放了自己的 zone 時，可以在群組設定「不比對的 zone」，或在差異清單按「不比對這個 zone」一鍵排除；改成員或排除的 zone 時會馬上重新比對。差異要在「沒有的那台」於差異出現、再過寬限時間（預設 30 分鐘，留給伺服器之間的複寫延遲）之後重新拉取過、仍然沒有，才算確認（成員是依序拉取的，用資料的時間判斷，不會拿別台還沒更新的舊資料下結論），列出哪幾台有、哪幾台沒有，並透過既有的通知設定發給管理員（事件「DNS 比對群組不一致」與「DNS 比對群組恢復一致」；同一批只通知一次，之後又多出來的再通知）。有成員上次拉取失敗或從沒拉取過時顯示「資料不完整」，先不判定。「立即檢查」可以馬上比對；群組表格與差異清單可以篩選、排序、匯出與挑選欄位；群組與異動都留稽核，只有管理員能管理。
- 同一組裡相同的紀錄只列一次：DNS 紀錄頁（有「合併比對群組裡相同的紀錄」開關，預設開）標出哪幾台都有與群組名稱；異常偵測「DNS 指向未登記的位址」與 IP 變更評估也是一筆紀錄一列或一個發現，列出所有伺服器（證據仍逐台列出）。不在同一組的伺服器不會合併。
- 異常偵測新增「DNS 比對不一致」：所有群組已確認的差異，列出 zone、名稱、型別、值、哪幾台有、哪幾台沒有。AI 工具 `list_anomalies` 也查得到。
- 已用真實環境驗證：PowerDNS 主要、BIND9 與 Technitium 次要（區域傳送）三台同組，一致、複寫中斷後只通知真的沒有的那台、恢復後發恢復通知。
- 升級：migration 0203、0204 新增資料表與欄位；既有紀錄在下一輪拉取補上正規化欄位，在那之前群組顯示「資料不完整」。主機端不需要設定。
- 子網路的「掃描範圍」，大子網路可以照實際遮罩登記：以前 /8 每輪照順序掃 4,096 個位址，繞一圈約 14 天，設備在兩次掃描之間被判成離線，系統的建議也只有「把子網路切小」（等於把網段記錯）。新的預設「自動」：4,096 個位址以內照舊全掃；更大的子網路，已知位址（已登記的 IP、最近 7 天 ARP 看過的位址）每一輪都掃，其餘位址每輪在背景探索 1,024 個，用來發現新設備。另有「整個子網路」「只掃已知位址」「只掃位址範圍」可選。子網路表單會依子網路大小說明每個選項怎麼掃；掃描代理負載面板只拿已知位址判斷是否超載，並顯示探索繞一圈要多久。需要掃描代理 1.18.0（代理會自動更新；舊代理不認得掃描計畫，照舊全掃）。升級：migration 0205 新增欄位，所有子網路都是「自動」；主機端不需要設定。

### 變更
- NAT 規則看得出啟用或停用：NAT 頁多了「狀態」欄（可排序、匯出）與狀態篩選，停用的那一列整列變淡、名稱加刪除線；編輯表單的開關改成「啟用」（預設開）。表單裡並排的欄位（來源埠、目的埠、NAT 反射等）下方補上間距，下一個欄位的標題不再貼著上一排。
- 背景作業直接在原本的畫面回報結果：各整合的「拉取／立即同步」、子網路 CSV 匯入、裝置匯入按下去，右下角出現「背景作業」面板，顯示轉圈、經過時間與進度，跑完顯示結果摘要或完整錯誤訊息（可以複製），並自動重新整理該頁清單。不用再先去作業頁、再去翻日誌才知道結果。換頁不會消失、重新整理後接著追；失敗的留到你自己關，成功的 20 秒後自動收起。
- 寬表格在桌面寬度把「操作」欄固定在右側，用滑鼠左右捲動時按鈕一直按得到（全站表格一次套用；手機不變）。
- IP 頁的「主機名稱來源」看得出每個名字是哪一台掃描代理或哪個整合回報的、最後一次什麼時候看到；超過一天沒人回報的直接標出幾天前，和目前採用的名稱不同的（例如 Windows 的 NetBIOS 名稱和 DNS 主機名稱不一樣）會標成黃色。IP 調查也列出回報者。
- Windows DNS 與 Windows DHCP：HTTPS（5986）逾時時，錯誤訊息會說明 Windows Server 預設只開 HTTP 5985。
- 子網路的 IP 指示計：卡片標題列右邊加了拉桿，可以縮放格子大小（8 到 32 px，每個瀏覽器各自記住）。標示 DHCP 等位址範圍的底線以前是淺青色，淺色主題下壓在綠色格子上幾乎看不見；現在淺色主題改用深一點的顏色、上面墊一條細分隔線，粗細也跟著格子大小。
- DNS 比對群組：成員選項改成「名稱 · 類型」；類型名稱本身帶括號，以前寫成「名稱（類型）」會括號套括號。
- RDP 連線可以用 3389 以外的連接埠：連線視窗多了「連接埠」，和 VNC 一樣。連接埠經過和 VNC 相同的檢查（1 到 65535、跳板與代理中繼允許的埠），並記進稽核。
- 合規頁依外部審查意見修訂，說法不超出佐證：「AI 不編造」改成「工具回傳明確的空結果並提示模型不可補造，模型最終回答要以實際使用的模型驗證」；主控台撤權統一寫成「新請求立即拒絕，開著的主控台在下一次檢查時中斷，最長 30 秒」；離職與調職分開（要停用帳號，不能只用強制登出，強制登出後 API 權杖仍有效；共用憑證要輪替）；LLM 全域開關寫明只控制 jt-ipam 自己發出的模型請求，外部 MCP 由自己的開關與權杖控制；稽核防修改限定在應用程式的資料庫角色；ISO/IEC 42001 的資料品質、事件記錄、事故溝通、預期用途寫得更精確；提示詞注入的措施寫成降低風險；每個測試連結固定到一個公開 commit，附上該 commit 的 CI 結果與測試結果。

### 修正
- NAT 規則在防火牆上停用時，jt-ipam 照樣當成啟用：MikroTik 直接略過停用的規則（NAT 頁看不到）、Palo Alto 與 FortiGate（VIP 的 status）沒帶停用狀態、OPNsense 的 Outbound NAT 與 1:1 用的是 enabled 欄位而只讀了 disabled。現在都同步成停用；停用的規則不算對外曝露。
- 說明文字裡「到哪裡設定」的選單路徑有十幾處對不上實際選單（例如工具頁 GeoIP 寫「設定 → 系統」、實際是「管理 → 系統設定」；「管理 → 整合 FortiGate」「整合 → OPNsense」是改版前的名稱；文件寫「管理 → 系統檢查」、實際叫「系統診斷」；英文清單夾著中文選單名）：三語介面、後端訊息、文件網站、README、安裝說明都改成和選單一字不差。新增守門測試，選單改名或移動時寫錯的路徑會直接被抓出來。
- 作業頁：有異動的 phpIPAM 搬移，結果欄顯示不出來（變數名稱衝突讓摘要整格壞掉）。
- Univention UCS：反解 zone 的 PTR 紀錄從來沒有讀進來（只讀正解 zone 的 A、AAAA），所以 UCS 的反解紀錄在各處都看不到。反解 zone 的名稱改從 zone 的 DN 取得，IPv6 反解 zone 也因此正確。
- 「主機名稱來源」的「最後回報」顯示的其實是名稱最後一次改變的時間，已經關掉的探測留下的舊名字看起來跟剛回報的一樣。現在改用任何一台最後一次看到的時間。
- OCS Inventory：LASTDATE 以前一律當成 UTC，但 OCS 存的是 OCS 主機的本地時間、沒有時區，UTC+8 的 OCS 最後盤點時間會超前 8 小時、甚至落在未來，盤點太舊的判斷也跟著偏（#51）。每個 OCS 整合現在有自己的時區：新建的預設跟 jt-ipam 主機相同（APP_TIMEZONE），升級前就有的維持 UTC（migration 0206）；換算後落在未來時，整合清單會提醒時區可能設錯。已經寫入的時間在每台電腦下次盤點時自動更正。
- FortiGate NAT：VIP 的對外 IP（extip）從來沒有讀，NAT 記錄連不到公網位址，從公網 IP 的頁面也查不到對外開了哪些服務（#52）。現在對外 IP 與單一位址的 IP pool 會連到 IPAM 記錄；位址不在整合的關聯子網路時，全站唯一完全相符也算；0.0.0.0、範圍、對不到或不唯一的都不連。
- 子網路的網路位址與廣播位址（路由器 ARP 表裡、MAC 是 ff:ff:ff:ff:ff:ff）在 IP 清單與指示計上顯示成未納管；異常偵測早就排除了。廣播、群播 MAC 也不再當成某台機器的 MAC 顯示。
- 子網路編輯視窗：剛打開就勾的項目（例如「啟用掃描」）會在選項載入完成時被蓋回去。
- 排程 AI 巡檢：以前跑在每 5 分鐘一輪、最多 10 分鐘的同步服務裡，巡檢一跑超過就被砍掉，5 分鐘後又整個重來（我們自己的站台有兩個晚上跑了兩次，其中一次 LLM 主機早就掛了），而且巡檢跑的那幾分鐘所有整合的同步都在等。現在改由獨立的 jt-ipam-ai-audit.timer 執行（最長一小時），開始打 LLM 時就記下這次嘗試，被砍或失敗都等下一個排程時刻，也不會和手動巡檢重疊。安裝與升級會自動設定，不需要另外處理。
- 表單沒通過伺服器的欄位檢查時只顯示「Invalid request」（客戶新增 ISOinsight 整合時看不出是沒選允許同步的子網路）。現在會列出欄位與原因，例如「允許同步的子網路：至少要選 1 項」，一次最多列三個欄位；所有表單都適用。ISOinsight 表單另外在存檔前先檢查，直接說明哪些必填欄位沒填、或要至少選一個允許同步的子網路。
- 從來沒讀 DHCP 的排除區間。Windows DHCP（Scope 的 Address Pool 裡「排除在發放範圍外」的位址）與 FortiGate（exclude-range）都把排除的位址算進 DHCP 範圍：DHCP 伺服器早就排除、設了固定 IP 的設備被標成「DHCP 範圍」，詳細資料還建議「把它排除在發放範圍外」。現在發放範圍扣掉排除區間後才寫入（Technitium 與 Check Point 原本就這樣做），排除區間本身也記下來，被排除的位址在 IP 清單、IP 詳細資料與 IP 調查標示「DHCP 排除」，並寫出是哪台 DHCP 伺服器、哪個區間。FortiGate 只對特定用戶端生效的排除（VCI/UCI 比對）不當成整段排除。升級：migration 0207 新增資料表，各台 DHCP 下一輪同步就會改寫範圍與排除區間。
- 逐一檢查每個 DHCP 來源讀了什麼。MikroTik 的靜態租約（RouterOS 的固定分配）以前沒讀，現在會讀。OPNsense 的發放範圍以前只讀 Kea，現在也讀 dnsmasq（OPNsense 25.1 起新安裝的預設 DHCP，有啟用才算）與 ISC（從 config.xml），dnsmasq 裡有 MAC 或 client ID 的主機讀成固定分配（沒有的只是 DNS 覆寫）。FortiGate 的 IP 指派規則中 action 是 assign 或 block 的不再算成固定分配。Windows DHCP：某個 scope 的保留讀不到時，以前用其他 scope 的結果整批取代，那個 scope 的固定分配就不見了；現在同步失敗並保留上一輪的資料，排除區間讀不到時也一樣。
- IP 詳細資料的回應現在帶有跟清單一樣的推導旗標（閘道、DHCP 範圍、固定分配明細、排除區間）；以前 IP 頁的固定分配提示框講不出綁哪張網卡、哪台 DHCP。
- ISOinsight 照原廠說明的方式接不上：原廠是 POST JSON 到 `/logon`，從回應取得 `SessionID`，再以網址參數 `sessionid` 帶給 `/isosvc?act=DhcpLease`；以前 Token 只能放在標頭。現在 Token 可以放在網址參數（名稱可設定），新增來源預設就是原廠的方式，既有來源可以在「進階設定」按「套用原廠說明的登入方式」。網址裡的 Session ID 在連線記錄、日誌與錯誤訊息裡都會遮掉。登入回 HTTP 200 但 `code` 不是 200、又沒有 Session 時，改報登入失敗，不再報成「回應格式不支援」。升級：migration 0208 新增兩個設定，既有來源維持把 Token 放在標頭。
- 部分印表機（Brother、Ricoh，包括 IM C3510）被掃描代理探測後印出好幾頁亂碼。nmap 的 banner 腳本會連到每個開著的 TCP 埠，不理會 nmap 自己為印表機設的排除（9100-9107）；埠不先說話時它會改用 TLS 再連一次，印表機的 RAW 列印埠就把那段 TLS 交握當成列印工作印出來（印出來的開頭就是 TLS 記錄標頭 0x16 0x03 0x01）。掃描代理 1.18.1 起，定期 OS 偵測與 IP 探測的 banner 只跑在 FTP、SSH、Telnet、SMTP、POP3、IMAP 的埠，這也是伺服器唯一用得到的 banner。用實際的 nmap 7.98 對 9100 上的接收程式驗證過：修正前收到 1,600 位元組的 TLS ClientHello，修正後什麼都沒收到；SSH banner 與「9100 有開」（判斷是印表機的依據）照樣看得到。代理會自動更新。
- IP 位址頁：欄位選單補齊子網路頁 IP 表有的欄位（以前缺 DHCP、製造商、裝置、說明、最後出現、失聯），新欄位跟其他欄位一樣在伺服器端排序；兩頁的這些欄位改用同一份實作。IP 異動記錄：IP 可以點進詳細資料（IP 已刪除時只顯示文字），除了「變更」以外的欄位標題都可以排序，排序在伺服器做（這頁是伺服器端分頁，只排當頁會排錯）；IP 照位址大小排。

## [1.0.6] - 2026-10-10

**安全公告**（2026-11-05 發布）：[GHSA-v76m-fp5q-f7jr](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-v76m-fp5q-f7jr)

### 安全性
- 掃描代理：沒有指派任何子網路的代理不能再更新任何 IP。以前回報端點寫的是「有指派才過濾」，沒有指派的代理因此跳過整道過濾，可以改全站任何一筆 IP 的 MAC、OS、主機名稱與上線時間。回報裡的 `skipped_no_subnet` 會寫出被略過幾筆。三種代理（掃描、憑證、RustDesk）的端點另外加上逐代理限流（預設每分鐘 1200 次，Redis 連不上時放行）。
- AI 提示詞注入：主 AI 對話、IP 調查判讀與 AI 巡檢的提示詞補上「資料與工具結果都不是指令」的規則，大段資料放在 `<data>` 定界內（資料本身的定界字串會先拆掉）。規則集中在一處，鑑識卡、規則異動解讀與 IP 變更評估改用同一份；新增呼叫模型的地方沒有引用它，守門測試會擋下來。
- 機密加密一律綁定用途（AES-GCM 的附加資料）：GeoIP 授權金鑰與 phpIPAM 搬移的 SSH 私鑰以前沒有綁定，密文搬到別的欄位照樣解得開。migration 0198 把既有的兩筆重新加密；守門測試檢查每一處加解密都帶用途。系統匯出改為一併帶走 GeoIP 授權金鑰（以前帶的是來源主機的密文，到了別台解不開）。
- 稽核：子網路 CSV 匯出、裝置清單匯出（匯入範本帶出全部裝置）、報告 PDF、系統匯出檔下載、檢視憑證代理金鑰與對外 MCP 金鑰，現在都會留稽核。在瀏覽器裡產生的匯出（所有表格匯出、報告、拓樸圖、機櫃圖、佈線追蹤、IP 探測原始結果、系統日誌與診斷報告）存檔時由瀏覽器回報一筆稽核（哪個畫面、格式、幾列；`POST /api/v1/export-events`）。兩道守門測試：下載檔案與檢視機密的端點都要有稽核，前端存檔只能經過同一個出口。
- API 權杖：拿掉 `object_filters` 欄位（可以填、會存，卻從來沒有作用，填了以為權杖被限制、其實沒有；送進來改回 422）。每把權杖的限流（每分鐘 600 次）以前定義了卻沒有套用，現在 REST 與 MCP 共用同一個計數；Redis 連不上時放行並記警告（比照代理限流，不讓所有用權杖的整合一起失敗）。
- 登入改成伺服器端工作階段：更新權杖只放在 HttpOnly Cookie（JavaScript 讀不到，路徑限 `/api/v1/auth`、SameSite=Strict，換發與登出另要 `X-Requested-With` 標頭），資料庫只存雜湊；每次換發都換一把新的，已經換掉的再被拿來用（超過多分頁同時換發的 60 秒寬限）視為被盜用，整個工作階段撤銷並通知管理員與本人。存取權杖帶工作階段編號，登出、強制登出、停用帳號、管理員重設密碼都立即生效（以前登出什麼都不做，更新權杖 14 天內一直有效）。改密碼會登出其他裝置。停用帳號時 API 權杖一併撤銷（以前重新啟用帳號，舊權杖就全部回來）。存取權杖改放分頁的 sessionStorage，不再放 localStorage；SSO 登入回來不再把權杖放在網址上。個人設定「安全」頁列出登入中的裝置，可以登出單一裝置或其他所有裝置；使用者管理頁可以強制登出。升級後需要重新登入一次（migration 0200）。
- 雙因素驗證（TOTP）：管理員可以在使用者管理頁的「登入安全」要求管理員或所有人使用；被要求但還沒設定的人登入時先完成設定（不會被鎖在外面），被要求的人不能自行停用。SSO 預設信任身分提供者自己的多因素驗證，可以勾選也套用。啟用時產生 10 組復原碼（各用一次、只存雜湊，可以重新產生），驗證器遺失時用來登入；管理員可以重設某人的雙因素驗證；只有一位管理員而他自己弄丟驗證器與復原碼時，在主機上執行 `python -m app.cli.bootstrap reset-mfa --username <帳號>`（同樣撤銷所有登入並留稽核）。同一組驗證碼不能再用第二次（以前 90 秒內可以重複使用），驗證碼錯誤也計入帳號鎖定（以前不算，知道密碼的人可以一直試）。
- 主控台：帳號被停用、被強制登出、登出那個登入，或被收回這個 IP 的連線權限時，已經開著的 SSH、SFTP、RDP、VNC、noVNC、BMC、RustDesk 網頁連線會在 30 秒內中斷並留稽核，畫面說明是哪一種原因（以前只在開啟那一刻檢查，可以一直用到關掉）。
- 稽核記錄：資料庫層也擋 TRUNCATE（migration 0201；以前一行指令就能清掉整條鏈）。安裝與升級會把稽核表交給一個不能登入的資料庫角色（`jt_ipam_audit_owner`），應用程式帳號只剩讀取與新增，停用保護觸發器、改寫、刪除、清空都做不到（以前應用程式帳號就是表的擁有者，可以停用觸發器）；升級跑遷移時暫時歸還、跑完立刻收回。還原備份或使用外部資料庫時執行 `sudo bash /opt/jt-ipam/scripts/jt-ipam.sh harden-audit`，系統診斷與 `doctor` 會檢查。設定稽核轉送時，每筆都帶自己與前一筆的雜湊，排程的錨定點也一併送出，外部收到的是一份可以獨立比對的鏈（以前錨定只寫在本機的檔案與系統日誌）。
- 機櫃嵌入圖與 Graylog DSV 的權杖：改為加密存放（以前明文存在設定裡），會到期（重新產生時選 30、90、180、365 天，既有的給一年，到期前通知管理員），設定頁不再直接回傳權杖，按「顯示」或複製網址時才取回並留稽核（migration 0202）。Graylog DSV 的明文 8088 埠要在設定頁打開「允許明文 HTTP」才服務（新安裝預設關；升級前已經啟用 DSV 的站台保留原本的行為），可以限制允許的來源位址，權杖也可以改放 `X-Auth-Token` 標頭。nginx 的存取記錄不再記下網址上的權杖（升級會修補既有的站台設定）。
- 每日備份加密：在「系統設定 → 每日備份加密」設定密碼後，每天的備份（pg_dump、backend.env、TLS、上傳檔）整包加密成一個 `.jtbak` 檔（scrypt 導出金鑰、AES-256-GCM 分塊加密，調換、刪改或截斷都解不開），明文刪除；以前資料庫與解密它的金鑰以明文放在同一個目錄。解密工具只需要 Python 與 `cryptography`，主機整台壞掉時也能用：`python3 backend/app/services/backup_crypt.py decrypt <檔案> --out <目錄>`。沒設定時系統診斷與 `doctor` 會提醒。
- 出站連線的位址檢查擴大到 HTTP 以外：主控台（SSH、SFTP、RDP、VNC、BMC）的目標不能是本機、link-local（含雲端中繼資料）或保留位址（IP 記錄是有寫入權限的人可以自己建的，以前建一筆 127.0.0.1 就能把 jt-ipam 當跳板），換發連線時就回 403 並說明原因；LDAP、SMTP、RADIUS、稽核轉送、跳板、phpIPAM 搬移、noVNC 連 PVE 在連線前解析並檢查（擋雲端中繼資料、link-local、多播；本機郵件轉送等本機位址允許）。BIND 9、Windows DNS、Windows DHCP 與憑證 SFTP 來源原本的檢查集中到同一處、規則不變，WinRM 改成每次連線都再檢查。管理員的允許清單（`OUTBOUND_ALLOW_CIDRS`）照樣優先。守門測試檢查每一處非 HTTP 的連線都經過檢查。
- 拓樸圖：只被授權部分物件的帳號以前整張圖看不到（403），現在看得到自己範圍內的裝置、子網路與兩端都在範圍內的連線；VPN 通道與虛擬機屬於全域資料不顯示，畫面上會說明。AI 工具 `get_topology` 同步。
- AI 對話的「確認執行」：執行前再過一次跟模型提出動作時相同的權限閘（以前只靠每個工具自己檢查管理員身分）。
- CI 加上 OWASP ZAP 基準掃描：每次推送都對真的 nginx 設定與正式建置的前端跑被動掃描與爬站，`deploy/zap-baseline.conf` 以外的任何警示都讓 CI 失敗（以前只在發版前手動跑）。
- 對外 MCP 金鑰會到期：產生或更換時選有效天數（30、90、180、365，預設 90），過期的金鑰一律拒絕；既有金鑰升級後給 90 天（migration 0199）。API 權杖、MCP 金鑰在到期前 14、7、1 天與當天各通知一次（API 權杖通知擁有者，其餘通知管理員；通知設定頁可以關或加 Email）。

### 新增
- ISO/IEC 27001:2022 與 ISO/IEC 42001:2023 的合規對照（`docs/COMPLIANCE_zh-TW.md` 等三語文件，官網另有獨立一頁，首頁與 README 有連結）：jt-ipam 已具備的控制（每一項附可驗證的測試或設定，以及對應的 ISO/IEC 27001:2022 與 ISO/IEC 42001:2023 附錄 A 控制項）、條文與控制項索引、導入組織要自己做的事（也標出對應的條文與控制項），以及建議的驗收案例。只寫已經做到的功能。
- 異常偵測「同一台主機多張網卡（ARP flux）」：衝突的 IP 上，可信的 MAC 全都屬於同一台裝置時，不再算 IP 衝突（以前是直接從清單消失、什麼都不說）。列出是哪台主機、每個 MAC 是哪張網卡（登記的 IP 或埠名稱），並附修法（`net.ipv4.conf.all.arp_ignore=1`、`net.ipv4.conf.all.arp_announce=2`）。
- 異常偵測「子網段混在同一個二層」：某個子網段 IP 的 ARP 回應用了另一個子網段正在使用的 MAC，或同一台交換器的同一個 VLAN 學到兩個子網段的 MAC。登記在多個子網段的 MAC（路由器子介面）、只登記沒在使用的舊紀錄不拿來判斷。

### 變更
- IP 衝突與「IP 頻繁更換 MAC」不再把疑似讀壞或過期的 MAC 算進去。疑似讀壞：只有一個來源回報、查不到廠商，而且是同一個 IP 另外兩個 MAC 拼起來的（或跟有多個來源佐證的 MAC 只差一個位元組），典型是 SNMP 剛好讀到路由器 ARP 表切換到一半。疑似過期快取：本地管理位址只有一台設備回報，而多個來源看到另一個 MAC。兩種都照樣列出並加標記。每個 MAC 顯示幾個來源回報，滑過可看是哪台設備的 ARP 表、哪個介面、什麼時候；IP 衝突加上可信度（另一台機器只有一個來源回報時為低）。MAC 歷程頁每個 IP 也顯示同樣資訊。
- AI 工具：`list_anomalies` 寫明回傳格式，指定單一類別時 `items` 改回傳陣列（附 `kind`）；`get_ip_history` 的 ARP 改成每個 MAC 一筆，附回報者、回報者數與可疑標記。

## [1.0.5] - 2026-10-09

### 變更
- Windows DHCP 與 Windows DNS（WinRM）：新增的連線預設改走 HTTP 5985，不再是 HTTPS 5986，因為 Windows Server 防火牆預設封鎖 5986；設定頁寫明原因、預設選「HTTP（5985，預設）」，「驗證 TLS 憑證」只在選 HTTPS 時出現。走 HTTP 時內容與帳密一律以 NTLM 加密（Windows DHCP 也改成明確要求，加密不了就連線失敗、不退回明文）。既有連線維持原本的方式：migration 0197 把沒記錄傳輸方式的 Windows DNS 伺服器明確記成 HTTPS，匯入舊版的匯出檔也一樣。
- 作業頁：背景作業的類型改顯示名稱（例如「Check Point 閘道同步（DHCP、ARP、租約）」而不是 `checkpoint_gaia.sync`），內部名稱放在下方小字；類型篩選也用名稱。
- Check Point 管理伺服器的設定視窗寫明閘道的 DHCP 設定、ARP 表與租約在「閘道」頁籤，並附上直接開啟的按鈕。

### 修正
- 表格匯出的關聯欄位輸出成內部編號而不是名稱（issue #50：電路的供應商、類型匯出成 `adbedc6c-…` 這種 UUID，而不是「Hinet」「DSL / VDSL」）。欄位原始值是編號、畫面上顯示名稱時，匯出改用畫面上的名稱（找不到名稱就留空）；所有有關聯欄位的表格都一併修正（裝置的地點、機櫃、單位，NAT 的位址，子網路的單位等）。電路的狀態與頻寬也改成跟畫面一樣，不再是 `active` 與原始 kbps 數字。

## [1.0.4] - 2026-10-08

### 變更
- Check Point 閘道（Gaia API）：ARP 表與 DHCP 租約改成預設就讀。帳號不能執行指令（Gaia 唯讀角色）、Gaia API 沒有 `run-script`、閘道上沒有租約檔，或閘道的 DHCP 伺服器沒開時，這兩項會標成略過並寫明原因（閘道標籤旁的資訊圖示），不算同步失敗、不發告警，DHCP 設定照常同步。DHCP 伺服器關閉的閘道，租約檔裡留下的舊租約也不再當成上線證據。升級時 1.0.3 建好的連線一併打開（migration 0196），不想讀的話在 Gaia 設定取消勾選「讀取 ARP 表與 DHCP 租約」。
- 匯出按鈕在選了檔案格式之後，到檔案存好之前都會反灰並轉圈，期間再選一次不會重複產檔：IP 變更評估（報告與關係圖）、所有表格匯出按鈕、機櫃圖、機房整排工具列、IP 拓樸圖與佈線追蹤。
- 儀表板的機櫃卡片：點機櫃圖本身（不只標題）也會開啟那個機櫃；機櫃裡的設備仍然點了到設備頁。
- AI 對話視窗：放大/縮小按鈕移到關閉按鈕前面，關閉固定在最右邊；關閉按鈕的提示文字改成「關閉」。

### 修正
- IP 變更評估關係圖與 IP 拓樸圖：在分頁切換途中量高度時，圖可能比視窗高（720 px 的畫面量出約 1,700 px），評估目標被擠到畫面外。現在版面還沒排好時量到的值會丟掉，高度也不會超過可視範圍。
- AI 對話跑比較久（查了好幾輪工具、模型比較慢）時，最後只顯示網路錯誤、沒有答案：模型在算的期間串流一個位元組都沒送，反向代理的讀取逾時（本產品的 nginx 設定是 30 秒）就把連線切斷，後端其實還在跑。AI 對話、IP 調查判讀與路徑追蹤的串流在等待時改成每 10 秒送一則保活訊息，代理設定不必改。對話還沒跑完就關掉時，也會一併停止呼叫模型。

## [1.0.3] - 2026-10-08

### 新增
- **Check Point 整合（Beta，第一階段）**（管理 → 外部系統整合的新頁面，R81.20）：
  - 透過 Management API 讀取管理伺服器（Security Management Server 或 Multi-Domain），唯讀：登入時要求唯讀工作階段，結束一定登出。一台管理伺服器管的所有閘道與政策套件都在裡面；Multi-Domain 填要同步的網域（每個網域各登入一次），政策套件也可以只挑幾個。
  - 同步閘道清單、網路物件（主機、網路、位址範圍、群組、含排除的群組）、存取規則（段落攤平、內嵌層標成「上層 › 內嵌層」、保留來源/目的的「除外」與命中數）與目的地 NAT（寫進共用 NAT 表，NAT 頁可篩選 Check Point）。大型政策分頁讀取（每次 500 筆）並有上限；某個區段失敗時保留它上一次的資料。
  - 接上 IP 詳細資料的防火牆反查（規則與物件可以點到那一筆）、規則異動偵測、IP 變更評估（防火牆規則與 NAT）、未授權 DHCP 的允許清單（閘道位址）、AI 對話（`list_firewalls`、`list_checkpoint_rules`、`list_checkpoint_objects`）、系統匯出/匯入（API key 或密碼維持加密）與排程同步。
  - 驗證方式用 API key（建議；在 SmartConsole 建一個 Read Only All 權限設定檔的管理員）或帳號密碼。金鑰不會回傳，也不會出現在錯誤訊息裡。migration 0194。
  - 依官方 API 文件與模擬伺服器開發，尚未在實機驗證。
  - **第二階段：閘道的 Gaia API**（閘道頁籤 →「設定 Gaia 連線」，或「手動新增閘道」；migration 0195）。每台閘道用它自己的 Gaia 帳號。唯讀（預設開）：閘道 DHCP 伺服器的設定，發放範圍扣掉排除區間後寫進發放範圍，發給用戶端的預設閘道與 DNS 會用在 IP 變更評估（「DHCP 子網路」對話框看得到）。選用、預設關：「允許執行寫死的讀取指令」用 `run-script` 跑兩個寫死的指令，讀 ARP 表（`ip -s neigh show`；每筆鄰居最後一次確認的時間記成 `arp:checkpoint` 上線證據，PERMANENT 與失敗的項目不算）與租約檔 `/var/lib/dhcpd/dhcpd.leases`（租約旗標、MAC、主機名稱；超過 32 MB 不讀）。Gaia API 沒有讀這兩樣的指令，所以要能執行指令的帳號，表單上會講清楚。測試連線講出 Gaia API 版本、DHCP 子網路數與能不能執行指令。移除 Gaia 連線或刪掉管理伺服器會收回它的發放範圍、租約標記與主機名稱。VPN 狀態還沒做。
- **Technitium DNS Server（DNS 與 DHCP）**：
  - DNS：「DNS 伺服器」多一個 Technitium 類型，拉回 A/AAAA/PTR，跟其他 DNS 一樣進正反解一致性、主機名稱來源。只讀取，不寫回。測試連線講出版本、帳號、讀得到幾個區域。Technitium 逐個區域給權限，沒有權限的區域不會列出來，畫面上會提醒。
  - DHCP：新的「Technitium DHCP」整合（管理 → 外部系統整合）。範圍扣掉排除區間後寫進發放範圍；保留寫進 DHCP 保留；租約只標記既有 IP 的租約、MAC、主機名稱，不新建 IP。停用的範圍不寫。「範圍」頁籤列出每個範圍發給用戶端的閘道、DNS、NTP、WINS、網域與租約時間。
  - 連線用 Technitium 的 API token，只需要檢視權限。token 放在 POST 表單送出，不出現在網址，錯誤訊息也不帶 token。HTTP 轉 HTTPS 時不跟隨，直接講出要改用的網址；token 權限給太多時會提醒。
  - IP 變更評估：位址是某個啟用中範圍發出去的預設閘道列為「嚴重」，是 DNS/NTP/WINS 或發 DHCP 的介面位址列為「高」；保留、發放範圍、租約與主控台網址照其他整合評估。評估規則版本升為 4。
  - 非法 DHCP 偵測會放行 Technitium 主控台的主機與各範圍的 DHCP 介面位址；刪除整合會收回它寫進共用表的資料。
  - 已用官方容器（15.6）實機驗證：唯讀帳號、真的 DHCP 租約、區域權限。migration 0192。

### 變更
- **文件與網站**：首頁新增 IP 變更評估卡片、三份 README 補上 IP 變更評估與 ISOinsight；功能清單補上關係圖排列與匯出、報告匯出；疑難排解新增「匯出 PDF 時其他操作一起斷線」「Windows DNS 憑證錯誤或連不到 5986」，RDP 那則改成預設 guacd 的說明；網站剩下的全形斜線改成半形。新增守門 `tests/test_docs_site_coverage.py`（三語段落數、每個整合都寫到、主要功能、全形斜線與破折號），發版清單加 5k。
- **IP 變更評估與 IP 拓樸圖再一輪**：關係圖預設改用「分層」（依影響分層，按鈕名稱縮短）；關係圖與 IP 拓樸圖往下佔滿視窗（依實際版面量測，不再用估計值；有滿版圖的頁面主版面底部留白從 88px 縮成 16px，縮圖移到左下避開 AI 對話按鈕）；關係圖可以匯出 SVG（向量圖，不加套件，包含分層的圈與標題）；「資料不足的項目」改成有表頭與分隔線的表格（分類、說明、影響的分析）；待辦依前置/變更/驗證/復原分區，各有色條、數量與一句說明；舊結果的「OCS #6」讀取時去掉重複前綴。
- **IP 變更評估：「舊位址仍有設備在用」也看防火牆的 ARP 表與 VPN 連線**：以前只看掃描代理、LibreNMS、Wazuh、Zabbix、OCS 的時間，只有防火牆看得到的機器（沒裝代理、沒被監控）改址時不會提醒。採信範圍跟上線判定一致：會過期的來源（各家防火牆的 ARP 表、目前連著的 VPN）才算，DHCP 租約不算。原因文字裡的來源也翻成「ARP 表（OPNsense）」這種寫法。
- **報告的 PDF 是真正的檔案，版面重新設計**：以前按「匯出 → PDF」會跳出瀏覽器列印視窗；現在由後端排版、直接下載 .pdf，內嵌中文/日文字型子集（在沒裝中文字型的電腦上也顯示得出來，文字可以選取與搜尋）。PDF、DOCX、ODT 三種報告版面一致：A4 直式、標題區加品牌色線、基本資料兩組一列、段落標題前有色條、深色表頭跨頁重複、斑馬紋、頁尾頁碼；影響清單從 8 欄併成 4 欄（處置/嚴重度、物件、原因、影響/證據），表格寬度剛好等於版面寬度，不再超出右邊界；阻擋與需覆核那一列的第一欄分別用紅色、橘色。新增 `POST /api/v1/reports/pdf`（只做排版、不讀資料；有大小上限、每人速率限制與同時份數上限）。安裝與升級會補裝 `fonts-noto-cjk`（下載約 60 MB），升級時連不到 apt 鏡像只會警告，PDF 匯出會說明缺字型，DOCX/ODT 不受影響；新的 Python 相依 `fpdf2`（LGPL-3.0）。
- **儀表板上方的數字卡可以點**：區段、子網路、已配發 IP、IPv4 容量點下去到對應清單；「24h 稽核事件」到稽核頁並只看最近 24 小時（標籤可以拿掉）。只有可以點的卡片才有浮起效果；非管理員的稽核卡不可點。
- **Windows DNS（WinRM）可以走 HTTP 5985，或接受自簽的 HTTPS 憑證**：Windows Server 防火牆預設只開 WinRM HTTP 5985，另外建的 HTTPS 5986 監聽通常是自簽憑證（客戶遇到 `CERTIFICATE_VERIFY_FAILED`）。DNS 伺服器設定多了「WinRM 連線」（HTTPS 5986 或 HTTP 5985，可另填連接埠），HTTPS 時可以關閉「驗證 TLS 憑證」。走 HTTP 時內容與帳密一律以 NTLM 加密，無法加密就連線失敗，不會退回明文。憑證不受信任時，錯誤訊息會說明怎麼處理。
- **IP 變更評估的關係圖（第二輪）**：節點畫上類型圖示（DNS 紀錄、防火牆規則、NAT、虛擬機、監控…），圖上方列出圖示說明；群組改成同一種類型一組（不再依影響細分）；可以切換四種排列：放射、樹狀（由左往右的卡片）、依影響分層、力導向，選過的記在這台瀏覽器；右下角有縮圖，點或拖曳就移過去；點節點的明細改在圖右側的面板（以前在圖下方，沒往下捲看不到）；「只是引用（不傳播停機）」改成白話：粗線是「對方停機時，這個也會中斷」，細線是「設定裡寫著這個位址，改址時要跟著改」；可以匯出 PNG；右邊框線被裁掉的問題修好。
- IP 變更評估結果頁：影響清單「物件與原因」第一行是類型標籤＋名稱、第二行是「原因：…」；展開的細節加上縮排、左側色條與底色，展開中的那一列同色，看得出是同一筆；「資料不足的項目」與「歷史」改成對齊的表格。
- **IP 變更評估的 AI**：執行中顯示做到哪一步與經過秒數（排隊中、整理資料、等候模型回覆、檢查回覆、請模型修正）；改用範本摘要時寫出原因；引用除了編號還附上物件名稱，滑過看原因，太多時先收起來。migration 0193。
- **IP 變更評估匯出**：報告可以匯出成 PDF、Word（.docx）、OpenDocument（.odt），含基本資料、AI 摘要、影響清單、資料不足、各階段待辦與覆核記錄；表格清單可以匯出成 Excel（.xlsx）、OpenDocument（.ods），每個分頁一張工作表；Markdown、JSON 照舊。全部在瀏覽器產生，不需要額外套件。
- 用詞：「模板」改成「範本」。
- **IP 變更評估的關係圖看得懂了**：一個 IP 常被二、三十筆 DNS 紀錄或反向代理引用，以前每一筆都畫成一個節點、每條線都寫字，四十幾個名稱和「只是引用（不傳播停機）」疊成一團。現在同一類、同一個影響、連到同一個物件的物件有 3 個以上就收成一個群組（例如「DNS（26）」），點群組在圖下方列出全部成員，需要時可以「在圖上展開」或「展開所有群組」；路徑上的物件（VM 執行在哪台主機、服務需要哪台 VM）照樣逐一畫出。線多時線上的字只在滑過或點選節點才顯示，連到評估目標的字放在外側那一端；排版把名稱寬度算進去；多了「符合畫面」。點節點時，DNS 紀錄等種類以前顯示成翻譯代碼，現在顯示分類名稱。
- IP 變更評估清單裡已取消的計畫整列變淡，跟進行中的分得開。
- **ISOinsight 排程預設開啟**：以前要先成功預覽一次才能打開排程開關。現在新來源的排程預設就開著、開關隨時可以切；還沒用目前的設定成功預覽過時，排程輪到也不會同步（不連線、不留同步記錄），來源清單標「待重新預覽」、最近結果寫「排程等待中：要先用目前的設定成功預覽一次」。升級時，還沒預覽過、排程關著的既有來源會一併打開（以前是開不了，不是管理員選的）；預覽成功過而排程關著的不動。migration 0191。
- IP 詳細資料「各來源最後出現」只列有設定的整合：沒設定 AdGuard 時不再有一列空的「AdGuard 設定」，LibreNMS 與 ARP 也一樣（有資料時照列）。只有子網路讀取權的帳號也適用（由 IP 詳細資料帶各整合有沒有設定，只有布林值）。

### 修正
- **匯出 PDF 會打掉後端工作程序**（正式站台，上線當天發現）：PDF 報告用的 fpdf2 會載入 numpy，numpy 底下的 OpenBLAS 一載入就呼叫 `mbind`，而後端服務的系統呼叫過濾擋掉這一類、預設是直接殺掉程序，同一個程序上的其他請求也一起斷。現在安裝與升級都會寫入一份 systemd 追加設定（`20-numa-syscalls.conf`），只放行設定自己記憶體 NUMA 位置的三個呼叫。開發與測試環境沒有這層沙箱，所以測試全綠也抓不到；另加守門測試。
- **版本資訊頁把沒選用的 FreeRDP 引擎套件標成紅字「未安裝」**（客戶 Ubuntu 26.04 桌面版）：預設引擎是 guacd，FreeRDP 那組套件（xfreerdp、Xvfb、ffmpeg、xclip，約 150 MB）只有選了 FreeRDP 引擎才會安裝，升級也只在選了時補裝，頁面卻列成缺少、還說「重新執行 upgrade 會自動補上」。現在沒選用時顯示「未選用此引擎」、不進缺少警告；選了之後缺了才是真的缺。
- 升級時安裝選用的 aardwolf 備援引擎失敗（Python 3.14 必然如此）不再印出兩行紅色的 pip ERROR：改成一行說明，pip 的原始輸出存在暫存檔、路徑寫在那一行。RDP / VNC 主控台走 guacd，不受影響。
- IP 變更評估：整合連線位址的名稱以前是「類型代碼 名稱」，Proxmox 這類沒有名稱欄位的整合會變成「proxmox proxmox」；現在是「產品名稱 名稱」（Proxmox 用叢集名稱），舊的評估結果讀取時也會整理。OCS 改用主機名稱、新位址已有紀錄時帶主機名稱。

## [1.0.2] - 2026-10-08

### 新增
- 版本資訊頁的「選用相依」多列 MAC 製造商資料庫（OUI）與 GeoIP。OUI 表是空的時候，IP 清單、MAC 歷程、異常偵測的製造商欄會全部空白，以前沒有地方看得出來；現在跟 Recog 一樣列出狀態與最後更新日期，點名稱到各自的頁面。GeoIP 要自己的 MaxMind 帳號，沒設定時顯示「未設定」，不列進缺少警告。
- **IP 探測可以取消**：探測卡住時（例如部署重啟時代理的回報掉了）以前要等滿 9 分鐘才會逾時。探測頁執行中多一個「取消探測」，取消後作業頁記成「已取消」、不發通知，代理之後送回的結果不會寫回，可以馬上再探測一次；寫稽核 `identify_cancel`。
- **IP 指示計的「未納管」格子**：掃描代理的「自動收錄」關閉時，掃到 IPAM 裡沒有的活位址以前直接丟掉，格子跟閒置一模一樣。現在不建 IP 記錄，只記下「看到過」（位址、子網路、哪台代理、最早與最近的時間，有的話附 MAC 與主機名稱），格子畫成橘色虛線框的「未納管」（超過一天沒再看到的變淡），圖例有數量，滑過看得到誰看到的、多久以前、MAC 與廠商；點格子照樣可以直接登錄。LibreNMS 的 ARP 表看到的未登錄位址也算。「未授權 IP」異常偵測也讀得到這些目擊（以前只看 LibreNMS 的 ARP）。只記指派給該代理、有開掃描的子網路內的位址，30 天沒再看到就清掉。migration 0186。
- **裝置類型新增「工作站」**（桌機、筆電等使用者電腦），並會自動判斷：裝置類型以前只在建立時決定一次，從 IP 頁「建立裝置」還寫死「其他」，Windows 11 筆電因此是「其他」。現在依這台裝置 IP 上代理回報的作業系統判斷（Wazuh、RustDesk、OCS，其次掃描代理的 nmap，再其次 OCS 機殼類型）：Windows 用戶端版與 macOS 是工作站、Windows Server 是伺服器，Linux 分不出用途不判斷，來源說法矛盾也不猜。只會改「其他而且沒人設定過」或「上次就是自動判斷」的裝置，人工、匯入或整合明確給的類型一律不動（新欄位 `devices.type_source` 記錄類型是誰定的）。不分筆電與桌機：沒有 OCS 時沒有來源分得出來，機殼類型在 OCS 卡片上看得到。LibreNMS 與 phpIPAM 的 workstation 以前併進伺服器，現在對到工作站；裝置匯入認得「工作站／電腦／筆電／桌機」等寫法。migration 0185。
- 儀表板機櫃卡片可以設定大小（設定裡的滑桿，50%～300%，跟著帳號）：整排照實際比例畫以後，矮的機櫃在高層架旁邊會比較小。
- 系統診斷多一個「資料統計」區：各類資料目前各有幾筆（區段、子網路、IPv4/IPv6、裝置、機櫃、DNS、DHCP、ARP、防火牆規則、稽核記錄等，分五組）。只在這台伺服器上計算，不會傳送到任何地方；大表在超大規模站台上逾時時改用資料庫估計值，前面標「約」。
- RustDesk 客戶端回報的作業系統也是 OS 來源（只用已對應到這筆 IP 的裝置），預設排在 OS 來源優先順序的最後；既有站台升級後自動補在最後。
- 作業頁可以搜尋（類型、目標、錯誤訊息）並依類型、狀態、觸發方式篩選，條件送到伺服器，分頁與總數跟著對。
- 作業頁看得到 RustDesk 與 ISC DHCP 代理的回報，以及 OUI、Recog、GeoIP 的資料庫更新（排程與「立即更新」都算）。以前只有伺服器自己排程拉的整合會留記錄。代理回報跟排程同步一樣每個來源只留一列，不會洗版；刪掉整合時它的那一列一起拿掉（所有整合都適用）。
- IP 詳情頁標題的 IP 左邊加上燈號，一眼看出上線、近期出現或離線，滑過顯示各來源最後看到的時間（與 IP 清單同一個燈號、同一套判斷）。
- **IP 探測頁顯示已經抓到、以前沒顯示的資料**（不多送封包、不擴大掃描）：Windows 的電腦名稱、網域或工作群組（RDP 與 SMB 講的）；每個 TLS 埠的憑證主體、簽發者、到期日（30 天內到期或已過期會標出）、指紋與金鑰；SSH 主機金鑰指紋；開放、關閉、過濾的埠數；耗時、跳數、推估的開機時間；每個名稱的來源（反解、NetBIOS、mDNS、nmap、RDP、SMB、憑證）；判斷的理由（例如 OS 指紋準確度不夠所以不採用、代理不是 root 所以沒做 OS 指紋、哪些服務只是照埠號猜的）。「跟上一次比」也比 MAC、作業系統、設備類型、名稱、SSH 主機金鑰與憑證；金鑰或憑證變了會提醒可能是重灌、換機或被冒充。掃描代理升到 1.17.4（自動更新）：多回報過濾的埠數、跳數、開機時間、憑證的有效期間與 SHA-256 指紋（自己從憑證算，不送整張憑證）、SSH 主機金鑰的 SHA256 指紋，以及哪些腳本輸出被截斷。
- **IP 變更評估**（第一階段：IP 改址、裝置除役；預設關閉，在「系統設定」打開）：改 IP 或拆裝置之前，找出哪些地方引用它。評估只讀，不會改任何設備或設定。從 IP 頁「改址評估」或裝置頁「除役評估」建立，或在新的「IP 變更評估」頁新增：先選子網路（可用單位、區段縮小，只列你可以修改的子網路），再輸入 IP；輸入沒有權限的位址會明講「沒有這個位址或所在子網路的權限」，IPAM 沒登記、不在管理的子網路、新位址所在子網路看不到也各有說明。分析新位址能不能用（已登記、保留、DHCP 保留或租約、最近有人在用、冷卻期、跨子網路要確認的項目）與舊位址的引用：DNS A/AAAA/PTR、DHCP 保留與發放範圍、五家防火牆的規則與別名（群組遞迴、偵測循環，依 VDOM/vsys 分開，停用與反向比對另外標）、NAT、Zabbix/LibreNMS/Wazuh/OCS/RustDesk、虛擬機、憑證的 IP SAN、子網路閘道與 DNS 伺服器、跳板與整合端點、說明裡提到這個位址的文字線索；除役另外看上面跑的虛擬機、佈線、電源、機櫃、電路、VPN。每個發現都附證據（觀察與收錄時間分開）、規則版本與證據強度；資料不足的地方（整合沒設定、資料過期、從沒同步、權限看不到、DNS 不存 CNAME 等）明列成「資料不足」，零發現不會說「安全」。計畫有版本、送審、覆核（阻擋項目不可核准、資料不完整只能接受風險並填理由、預設不能覆核自己的計畫）、開始維護前重新分析比對證據、驗證；待辦依結果自動產生（前置、變更、驗證、復原），都是人工操作。可匯出 Markdown/JSON；AI 可以摘要、回答追問、草擬待辦，但只根據看得到的資料、引用要驗證，不合格改用範本摘要，AI 關閉時一切照常。MCP 新增 impact_* 工具（建案要伺服器簽發的草稿憑證）。所有讀取依當下權限重新過濾，連數量、資料來源清單與範本待辦也是（看不到的項目不會從數字透露）。**審核人**在「系統設定 → IP 變更評估」指定（使用者或群組）：有名單時只有名單裡、看得到目標的人能覆核，送審時通知他們；沒有名單時對該 IP 或裝置有修改權限的人都能覆核，送審通知管理員；覆核結果通知建立者（通知矩陣兩個新事件）。計畫頁寫出「送審給：…」，只有輪得到的人才看到「覆核」，清單可勾「待我覆核」。Migration 0187。
- 未納管的位址在子網路的 IP 清單也自成一列（以前併在閒置區間裡看不到）：虛線橘點、「未納管」標籤、主機名稱、MAC 與廠商，說明欄寫誰看到的、多久以前。點指示計的未納管格子或清單的那一列，會先進到這個位址的頁面（沒有記錄，所以只列看到它的來源提供的資訊），右上有「探測」「新增」「返回」；新增完直接換成那筆記錄的 IP 頁。
- **ISOinsight 整合（Beta）**（「管理 → 外部系統整合」的新頁面）：登入 ISOinsight 的 HTTP(S) 介面（`/api/logon`，GET 或 POST form/JSON 由管理員明確選擇、不自動切換；Cookie Session 或設定好的回應 Token），讀取 DHCP 租約（`/isosvc?act=DhcpLease`）。只讀，不改設備任何設定。每個來源必選允許同步的子網路，而且必須都屬於同一個單位；在範圍內以最長首碼配對，重疊而無法唯一判定的列為未配對，不猜。只有租約期間內、沒有 MAC 衝突、配對唯一的那一筆會碰 IP 記錄：MAC 與主機名稱照既有的來源優先序（人工維護的值不會被蓋、名稱空白或 MAC 不合法不清除），標上「有 DHCP 租約」，不碰上線時間；這種情況下可以新增 IP（可關閉）。租約另外保留成來源觀察（各自的時間與品質標籤），不依「這次沒出現」推定釋放。提供分階段測試連線、不寫入的預覽、立即同步、成功預覽後才能開啟且登入失敗會自動暫停的排程、處理結果互斥計數的同步記錄，以及依可見子網路過濾的 AI 唯讀工具（`list_isoinsight_leases`）。密碼、Cookie、Token 與 GET 登入的 Query 不會出現在日誌、作業記錄或測試結果。待真機驗證：登入回應、可用的方法、是否全量與時區。

### 變更
- **IP 變更評估第二階段：交換器維護、節點停機與服務依賴**（migration 0189）。
  - **服務**：在「IP 變更評估 → 服務」登錄業務服務與它依賴的裝置、虛擬機、IP，依賴分群組（每群組都必要，群組內 k 個可用才滿足）。兩條線、兩張網卡不會自動算成備援，要明確設定。看要全域讀取、改只有管理員。
  - **交換器維護**：沿實體佈線（含跳接面板穿透）找出接在這台交換器上的裝置。所有連線都經過它的列「模型內中斷」並附路徑；還有別條連線的列「備援待驗證」（bond/LAG/VLAN 狀態不明）；另一條路最後也只回到同一台交換器的不算獨立備援。交換器 MAC 表只能推定「可能中斷」。
  - **節點停機**：節點上執行中的虛擬機跟著停；可選「先遷移再停機」「意外故障交給 HA」，HA 只代表有設定，容量、quorum 等沒有資料就列備援待驗證，不保證會恢復。
  - **服務判定**用三值邏輯（可用/不可用/未知），依賴循環會被找出來並列為未知；可以多台一起停機一次合併計算（最多 20 台）。
  - 裝置頁的入口改成「變更評估」下拉（除役、維護、停機），結果頁多一個「關係圖」分頁（手機改清單）。
  - AI 對話也能準備交換器維護與節點停機的評估草稿（`impact_prepare_scenario` 帶 `mode`、`also_down`）。
  - ISOinsight、AdGuard（DNS 改寫與用戶端設定）、RustDesk 也成了評估的資料來源；之後每個新整合都要接上評估或寫明不需要的理由（有守門測試、發版清單有一項）。
- **「IP 申請審核設定」改名為「申請審核設定」，分成「IP 申請審核」與「IP 變更評估審核」兩個頁籤**，各自設定審核關卡（migration 0190）。
  - IP 變更評估可以選：對目標有修改權的人（預設，升級前的行為）、僅管理員、管理員＋指定人員、多組會簽（每一組都要核准）、依序多關卡（逐關通過）。每一關的審核人還是要看得到目標；管理員任何一關都能核准。
  - 依序模式送審時先通知第 1 關，通過一關再通知下一關；退回修改或撤回後重新送審，關卡重新算。評估頁顯示各關進度，送審確認會說明這次照哪種方式審。
  - 原本在「系統設定」的評估審核人名單與「允許自己覆核」搬到這裡；升級時自動沿用（有名單＝指定人員，沒有＝有修改權的人）。舊網址 `/ip-request-policy` 會轉到新頁面。
  - 新 API `GET`/`PUT /api/v1/change-impact/review-policy`；計畫多回 `review_mode`、`review_steps`；AI 的計畫清單工具會附上審核進度。
- IP 變更評估：已取消的計畫可以「重新分析」（先恢復成草稿）；按「送審」會先跳出確認，列出送出後會通知哪些審核人（沒有名單時是管理員；名單裡沒人看得到目標時會提醒），確認才送出；決策狀態改稱「有阻擋項目」「沒有已知的阻擋項目」。
- ISOinsight 標示為 Beta（頁面、功能清單、API 手冊）；進階設定把登入路徑與帳號、密碼參數名放同一列，租約路徑獨立一列。
- **IP 變更評估補齊既有功能裡的 IP 參照**：盤點所有存了位址、主機或網址的欄位後，補上評估原本沒讀的幾類。
  - 改 IP：線路（ISP）的 IP、閘道、DNS；較新整合的連線位址（AdGuard Home、ISOinsight、PVE/ESXi 叢集的其他節點、OCS 資料庫、RustDesk 伺服器、舊式掃描代理、Webhook）；jt-ipam 自己的系統設定（LDAP、SMTP、AI 模型、稽核轉送、OIDC/SAML 身分提供者）；掃描代理看到這個位址在發 DHCP，或 DHCP 回應把它當預設閘道發給用戶端。
  - 新位址：有尚未配發的 IP 申請（待審核或已核准）、落在 IP 範圍裡（列出用途）。
  - **服務**：以前只有交換器維護與節點停機會看服務登錄。現在除役裝置時，裝置、它名下的 IP 與上面執行中的虛擬機視為永久停機，照同一套 k-of-n 判定哪些服務會中斷；改址時列出依賴這個位址的服務，以及端點寫了這個位址的服務（用戶端要改）。沒有登錄服務的站台不會因此多一筆資料不足。
  - Wazuh 代理以固定位址註冊（registerIP 不是 any）時另外列出：改址後管理端會拒絕它，要重新註冊。
  - 整合名稱、設定名稱、欄位與用途在句子裡翻成文字，不再露出 `scan_agent`、`dns_servers` 這類代碼。
  - 新的守門測試：資料表裡每個存位址、主機或網址的欄位，評估都要讀，或寫明不用讀的理由（`tests/test_change_impact_column_coverage.py`）；之後新增這類欄位沒處理，測試就會失敗。
  - 修正：同一類別裡第二筆「權限不足」會被吞掉（沒有全域讀取的人只看得到 VPN 端點那筆，看不到整合端點）；資料不足的項目現在會標出影響的是哪一項。
- **管理選單的外部系統整合收成一個子樹「外部系統整合」**（預設展開、可收合），子項目只寫產品名（DNS、LibreNMS、OPNsense…、Graylog），已設定的整合名稱後面有綠色勾；英日文的子項目也統一成產品名。
- Zabbix 的「監控涵蓋缺口」改稱「未監控的位址」。
- RustDesk 網頁連線的效能列（延遲、位元率、每秒張數、編碼）預設不顯示：畫質選單多一個「顯示效能資訊」，勾了才出現，記在這台瀏覽器。
- RustDesk 的圖示改成跟 RDP、VNC 同一家族：螢幕外框裡兩個上下錯開的半圓（取 RustDesk 標誌的意象但不照抄），以前用的是一般的電腦圖示。
- 開發：發版 e2e 的「依序跑」清單多登記 `change-impact.spec.ts`、`change-impact-m2.spec.ts`（前者會把 IP 變更評估整個關掉再打開，平行時另一支的精靈碰上功能被關而假失敗），守門測試也改成偵測各功能自己的全站設定（`/…/settings`、審核關卡）；8 支 spec 不再寫死 admin 密碼，改讀 `E2E_ADMIN_PASS`。

### 修正
- IP 變更評估的新位址：DHCP 保留與集區以前用舊位址的子網路判斷整合範圍，重疊網段裡另一個單位的 DHCP 保留同一個位址，會變成「新位址已被保留」的阻擋項目。現在看目標子網路：範圍外的不算；整合沒設範圍又落在重疊網段時降為推定，並列入資料不足。
- DHCP 集區使用率（「集區快用完」告警）以前把全站所有 IP 記錄拿來比對範圍：兩個單位用同一段位址時，另一個單位的 IP 也算進來，出現「已用 12/10」這種假告警，而且每輪都把全站 IP 載進記憶體。現在只算集區所屬子網路的 IP（整合同步的集區依 CIDR、整合的範圍設定、最具體的子網路判斷；仍分不出來就不計入，不發假告警），計數在資料庫裡完成。IP 清單的「在 DHCP 範圍」標記也一樣，另一個單位同一段位址的集區（不論手動或整合同步的）不會再標到這邊的 IP；「DHCP 伺服器（自動）」（防火牆的 API 位址）也只標在防火牆所屬的子網路；IP 詳細資料與調查報告的防火牆區塊，NAT 依這一筆 IP 記錄找（以前取同位址的第一筆，可能顯示另一個單位的 NAT）；AI 鑑識卡與防火牆規則解讀遇到同位址多筆時，列出每個候選子網路與單位並說明無法確定，不再挑一筆說成事實。
- **每日備份失敗沒有人知道**：資料庫裡一張不是 jt-ipam 角色擁有的殘留資料表讓 `pg_dump` 每次都「permission denied」，實際站台的備份因此至少失敗了六週，每天只留下一個空目錄；系統診斷頁沒有這一項，`jt-ipam.sh doctor` 看到「最新的備份目錄存在」就說正常。
  - 系統診斷新增「每日備份」：失敗、超過 48 小時沒有成功、排程沒啟用都會標出來，失敗會發系統告警給管理員；權限造成的失敗直接列出要執行的指令。
  - 備份腳本每次執行都寫 `/var/backups/jt-ipam/last-run`（結果、時間、最後一次成功、失敗原因）；先寫到暫存檔、成功才換名，失敗不會再截斷同一天稍早成功的那份，也不會留下空目錄。
  - `jt-ipam.sh doctor` 改看狀態檔與實際的備份檔。
  - 升級時會更新 `/usr/local/bin/jt-ipam-backup.sh`（以前只有全新安裝會複製，備份腳本的修正到不了既有站台）。
  - INSTALL 文件更正：安裝腳本本來就會啟用每日備份（文件寫成不會）。
- 掃描代理回報偶發 500（資料庫死結）：代理會同時送逐子網路回報與背景探測結果（逾時也會重送），兩筆交易涵蓋同一批 IP 時會互鎖，prod 兩週出現 28 次，那一筆回報整個丟掉。現在同一台代理的回報排隊處理（不同代理照常平行），主機名稱的整批寫入也依 IP 排序。
- 排程同步偶發「同步失敗」（資料庫死結）：防火牆 ARP 與 DHCP 租約的同步跟同時在寫同一批 IP 的掃描代理回報互鎖，prod 兩週 OPNsense 同步失敗 53 次，整合頁因此每天亮好幾次紅燈。OPNsense、pfSense、FortiGate、Palo Alto、MikroTik、Windows DHCP、Kea 的同步遇到死結會整筆重做一次，第二次還失敗才記成失敗。
- IP 變更評估的交換器維護：交換器 MAC 表（FDB）推定以前把保留一年的歷史全部算進來，一個月前就搬走的機器也會被當成接在這台；現在只看「目前仍有效」的條目（預設 24 小時內看到，與拓樸圖相同）。兩台一起維護、剛好有同名的埠時，上行埠判斷也不再把兩邊的 MAC 加在一起。
- **全站權限稽核（資安）**：逐一檢查各端點與 AI 工具的物件範圍，修正以下漏洞。
  - 語意搜尋 API 完全沒過濾權限：任何登入帳號（含零權限帳號與 API 權杖）都拿得到全站子網路、IP、主機名稱、裝置與說明。現在依可見範圍過濾，不列歸檔。
  - 子網路與 IP 的編輯可以指派掃描代理、主控台出口、跳板（代理與跳板會照這個設定掃描、替人開主控台到別的網段），現在只有管理員能改；關掉異常偵測或 AI 巡檢也是。
  - 變更子網路的區段或單位、區段的單位、IP 的單位以前只要寫入權：搬到自己是管理員的單位底下就拿到管理權限，也能把資料推進或移出別的單位。現在要對物件有管理權限、對目的地有修改權限。
  - IP 可以掛到看不到的裝置，還會順手改那台裝置的主要 IP；裝置建議會回看不到的裝置。
  - phpIPAM 相容 API 刪 IP 只要寫入權（REST 要管理權限），也不寫異動記錄、不進冷卻期。
  - 「失聯 IP 提醒」唯讀就能發給所有管理員與外部通知管道，筆數照送來的清單算。
  - IP 與裝置的關係圖、IP 清單的裝置名稱、裝置清單的對應 IP，會帶出看不到的物件。
  - AI 對話的裝置工具回這台裝置所有 IP（含看不到的子網路）；IP 申請清單的判斷跟 REST 不同；IP 歷史在重疊網段會混到別的單位的 ARP；查子網路時「看不到」與「不存在」回不同訊息。
- 連線管理頁上方的說明更新：以前只講 SSH，還提到已經拿掉的下拉「另開視窗」；現在列出 SSH、RDP、VNC、PVE 主控台、BMC、RustDesk，點按鈕在新分頁開啟。
- 日文介面的作業系統名稱（網路裝置、印表機、未知等）以前一律顯示英文，現在有日文。
- Wazuh 的作業系統以前只顯示平台與版本號，Windows 11 就成了「windows 10.0.26200.9457」（Windows 11 的核心版本號仍是 10.0）。現在向 Wazuh 多拿產品名稱（如「Microsoft Windows 11 Pro」）並優先顯示（裝置頁、Wazuh 整合頁、OS 來源、調查）；沒有產品名稱時 build 22000 以上會寫成 Windows 11。資料庫 migration 0184 新增 `wazuh_agents.os_name`，下一輪 Wazuh 同步補上。
- **憑證派送的 SFTP 來源釘選主機金鑰**（資安）：以前每次連線都不驗主機金鑰、又用密碼登入，網路中間的人冒充 SFTP 主機就拿得到密碼。現在第一次連上時記住主機金鑰（寫稽核 `cert_source_pin_host_key`），之後每次都要相同，不同就拒絕連線並列出記住的與現在的指紋；改了主機或埠就重新記；主機真的換了金鑰時，在來源設定按「重新信任主機金鑰」（寫稽核）。表單送來的指紋一律不採用。
- **工具頁的 HTTP 檢查**（資安）：擋掉 jt-ipam 主機自己的區網位址（以前只擋 127.0.0.1，打得到只綁區網介面的本機服務）；完全沒有任何檢視權限的帳號不能用（比照 AI 對話的總閘）。
- IP 頁的 RustDesk 按鈕改成「RustDesk 連線」，跟「SSH 連線」「RDP 連線」一致。
- RustDesk 頁的說明加上警告：接收客戶端回報的 TCP 21114 不要對網際網路開放（收回報不需要登入，開放出去任何人都能送假的回報與告警），只開給內網，外部客戶端走 VPN 或限定來源 IP。
- RustDesk 客戶端回報的 Linux 作業系統以前照原文顯示成「Linux 24.04 Ubuntu」、平台小字寫「ubuntu」，現在整理成「Ubuntu 24.04」、平台寫「linux」（RustDesk 頁、IP 與裝置頁、OS 來源都一樣）。
- IP 探測頁的摘要以前只顯示「網卡廠牌」、沒有 MAC 本身；手機的隨機（私人）MAC 查不到廠牌時整格是「—」，看起來像沒抓到 MAC。現在顯示 MAC 位址，查得到廠牌的附在後面，隨機位址標「隨機（私人）位址」並說明為什麼查不到廠牌。
- RustDesk 網頁連線在剛開始連線（檢查解碼器、換票證）時按「中斷連線」以前沒有作用、連線照樣接下去，現在會直接取消。
- **全站表格的欄寬分配**：只要有一欄會「超出顯示…」，表格就用固定排版，多出來的寬度以前全部平均分給沒指定寬度的欄 —— 名稱、IP 欄空蕩蕩，日期欄卻被擠到換行；拉寬一欄時空間也從其他欄挪過來，剛拉好的欄又變了。現在（可以橫向捲動的表格）多出來的寬度按各欄比例分配；第一次拖拉時每一欄固定在當下寬度，之後拉哪一欄就只動那一欄，右邊多出來的空間留白。在共用設定一次套用，所有表格都適用。
- 異常偵測「IP 衝突」的 MAC 欄排版：MAC、廠商、誰看到的、時間以前擠在一起，MAC 與廠商名稱被折成兩三行、各列對不齊（樣式寫在 scoped 裡，表格儲存格套不到）。現在每列同一組欄寬、MAC 與廠商不折行。
- CodeQL 判讀後的三個修正：nmap 候選名稱的拆分改用線性的正規表示式（以前在長空白字串上會二次方回溯，目前靠長度上限擋著）；掃描代理連回伺服器明確要求 TLS 1.2 以上（**掃描代理 1.17.3**）；工具頁路徑追蹤的錯誤改送代碼、照語系翻譯，底層例外原文只給管理員（以前任何帳號都看得到，而且英日文介面也是中文）。
- 文件與 README 的 Beta 標示跟系統畫面對齊：Proxmox VE 主控台、RustDesk 整合與網頁連線不再標 Beta（畫面上早就沒有），只剩 BMC 序列主控台是 Beta。
- 系統診斷「背景作業」的時間以前直接印 UTC（看起來慢了 8 小時），現在換成觀看者的時區。
- 作業頁裡 IP 探測、代理回報與資料庫更新的結果欄以前永遠是「新增 0、更新 0、失敗 0、總數 0」（這幾種作業沒有新增、更新可言），現在直接顯示結論，例如「Windows 主機．Windows．開放的連接埠 5 個」、「裝置 3．上線 2．對應到 IP 1」；失敗但沒有錯誤訊息的寫「失敗（沒有錯誤訊息）」。
- 系統診斷的「背景作業」以前看任何一筆作業記錄，代理回報與探測會把停擺的同步排程遮掉；現在只看排程同步寫的記錄。GeoIP 排程腳本結束時關閉資料庫連線（以前可能讓 systemd 把每次都記成失敗）。
- 稽核記錄的動作欄：較長的動作名稱（如 `rustdesk.web_session_close`）會蓋到右邊的差異欄。欄位加寬，超過欄寬的用「…」收起來，滑過看完整名稱。
- 儀表板機櫃卡片的大小比例：以前每座機櫃各自縮到放得下，高的被縮小、矮的維持原尺寸，並排時看不出誰高誰矮；現在整排用同一個比例。寬的層架（KALLAX、90 公分層架）在縮圖裡也不再被壓窄。
- 掃描代理「自動收錄」的說明寫錯了：說關閉時掃到的未登錄位址仍會出現在異常偵測裡，實際上掃描代理不會留下它（只有 LibreNMS 的 ARP 表也看得到時，才會出現在「未授權 IP」）；「橘色標記」也改成實際的紫色。IP 指示計現在也會把 LibreNMS ARP 自動建立的位址標成自動收錄（以前只有清單有標）。
- 異動記錄的來源「system」「user」沒有翻譯（IP 詳情的異動記錄與「IP 異動」頁的來源篩選、標籤都是），現在顯示「系統」「使用者」；「IP 異動」頁以前所有來源都顯示英文代碼，也一起改成與 IP 詳情相同的名稱。加了守門測試，新增來源沒翻譯會擋下。
- IP 探測的判讀錯誤：nmap 本身失敗（結束碼非零、輸出裡沒有這台、逾時）以前一律顯示成「主機沒有回應」，現在顯示失敗原因；IPv6 位址的探測一定失敗（代理沒有加 `-6`，定期 OS 偵測也一樣）；指紋沒結論時作業系統是「—」，現在採用 SMB 講的 Windows 版本（Samba 自稱 Windows 不採信），只有 RDP 時寫「Windows (build N)」；顯示的 MAC 改成跟算網卡廠牌用的同一個，這次看到的 MAC 不同時另外標出；照埠號猜的服務在連接埠表標「照埠號猜」；上一次沒回應或失敗時不再把所有埠列成「新開」；被截斷的腳本輸出標「（已截斷）」。
- 未納管的位址看不到 MAC：掃描代理跟遠端子網路不在同一個二層網路時拿不到 MAC，而 LibreNMS ARP 表裡看到的未登記位址其實從來沒有合併進來（只比對 ARP 列的子網路欄位，LibreNMS 的列沒有這個欄位）。現在 LibreNMS 的 ARP 也會合併（這個子網路是包含該位址、唯一最細的那一個時才算，重疊網段不猜），MAC 取最新的那筆，殘缺的 MAC（例如 26:00:00:00:00:00）不顯示。指示計因此也會多出原本漏掉的未納管格子。
- IP 探測頁的推測類型：「推測，可能不準」空間不夠時整句換到下一行，類型標籤也不再斷成兩行。

## [1.0.1] - 2026-10-06

### 新增
- **RustDesk 網頁連線：Windows 免安裝受控端遇到系統管理員視窗與 UAC 時有提示，也可以請求提權**：免安裝執行的 RustDesk 只有一般使用者權限，Windows 不讓它對「以系統管理員身分執行」的視窗送鍵盤滑鼠，UAC 確認畫面也看不到。以前網頁版完全沒處理受控端送來的這些通知，畫面照常更新卻不能操作，看起來像卡住。現在狀態列顯示「免安裝版」，前景是系統管理員視窗或正在顯示 UAC 時，畫面上方會提示原因；工具列的「請求提權」有兩種方式：由受控端確認（那台要有人按 UAC），或用受控端的系統管理員帳號（不用碰那台；帳號密碼直接加密送到受控端，jt-ipam 伺服器看不到，也不會記住）。每次提權都記稽核 `rustdesk.elevation_request`（方式與結果，由瀏覽器回報，不含帳號密碼）。在受控端安裝 RustDesk（裝成服務）就沒有這個限制。
- **所有主控台顯示連線時間**：SSH、SFTP、RDP、VNC、PVE 主控台、BMC、RustDesk（遠端桌面與檔案傳輸）的狀態列多一個計時（時:分:秒），滑過看開始時間；斷線後停在這次連了多久，重新連線從 0 開始，RustDesk 自動重連中照樣計時。
- 連線多久也記進稽核：SFTP 與 BMC 結束連線時補記 `duration_seconds`（SSH、RDP、VNC、PVE 主控台、RustDesk 本來就有），並加了守門測試，之後新增的主控台也要記。「調查」的遠端連線記錄顯示每次連了多久。

### 變更
- 相依套件：Vue 升到 3.5.43（`@vue/server-renderer` 屬性名稱的 XSS 弱點 GHSA-g2v6-rqmx-r4w6）、`source-map-js` 1.2.2（GHSA-68fv-2mgg-jv7q）；開發用的 `eslint-plugin-vue` 升到 10，連帶 `postcss-selector-parser` 7.1.6（GHSA-rj75-hqrm-r3gf）。

### 修正
- 作業系統是深色、jt-ipam 用淺色主題（或反過來）時，下拉選單裡的說明文字看不見（例如 RustDesk 網頁連線的「畫質」與「請求提權」選單最後一塊空白）：瀏覽器自己的配色以前跟著作業系統，沒指定顏色的文字變成白字白底。現在跟著 jt-ipam 的主題，捲軸與原生控制項也一致。
- **RustDesk 裝置明明在線卻時而顯示離線**：開源版 hbbs 只認 30 秒內有 UDP 註冊的裝置，UDP 掉包、或走 TCP／WebSocket 連 hbbs 的客戶端會被說成離線；以前每 5 分鐘的完整回報只信 hbbs，在線的裝置被改成離線，下一個客戶端心跳又改回上線。狀態跳成離線時，同一個位址有兩個 ID 的裝置對應也會掉，IP 編輯畫面的「啟用 RustDesk 連線」就跟著不見。現在 hbbs 說在線、或 45 秒內收到過客戶端心跳，就算上線。

## [1.0.0] - 2026-10-05

### 新增
- **文件站新增「導入流程」**（`docs/adoption.html`，繁中、英文、日文）：企業分六個階段導入 jt-ipam（安裝與安全；IP 規劃成為唯一依據；
  掃描代理帶來的探索與上線狀態；用整合印證現況；裝置與實體；維運與自動化）。內容有導入順序圖、階段總表（目標、要開啟的功能、前置條件、
  完成標準）、一週快速上線與一季完整導入兩種節奏、整合的建議順序與理由，以及每個階段要設定什麼、要檢查什麼、常見地雷，用詞都照畫面上的名稱。
  每一頁文件的頂列、首頁頁尾與安裝區塊都有連結。頂列的文字連結改成在擠成兩列之前就收起（首頁英文版原本在 821 到 860 px 就會擠成兩列）。
- **RustDesk 網頁連線：「傳送文字」可以直接打字輸入。** 視窗除了 **放到對方剪貼簿**，多了 **直接打字輸入**：以美式鍵盤配置
  逐字用 map 模式送出按鍵（可列印的 ASCII、換行送 Enter、Tab；大寫字母與需要 Shift 的符號前後加送 Shift），每個按鍵間隔約
  8 毫秒、最多 2000 個字元，可以按「停止輸入」。有其他字元（中文、全形、emoji）時不打，提示改用剪貼簿。唯讀檢視或對方關閉
  控制權時兩個動作都不能用。終端機、登入畫面等不接受貼上的地方也能用；提示文字說明對方的鍵盤配置不同或 Caps Lock 開著時，
  大小寫與符號可能不對。
- **RustDesk 網頁連線：多螢幕與畫質。** 工具列新增 **螢幕** 選單（只有一個螢幕、而且沒有可選的解析度時才不顯示；單一螢幕時裡面只有解析度子選單），列出每個螢幕與大小，標出目前的與
  主螢幕；選了就切換（一次看一個），點擊也落在那個螢幕上：座標加上螢幕在受控端虛擬桌面的位置，主螢幕左邊或上面的螢幕與 macOS 的
  Retina 螢幕也正確。其他螢幕的畫面會丟掉；正在看的螢幕被拔除時出提示並回到主螢幕；同一個螢幕改解析度不算切換；自動重新連線後回到
  原本選的螢幕。不是唯讀檢視時有 **解析度** 子選單，列出受控端回報的解析度與原始解析度。**畫質** 選單可以設定畫質（低、平衡、最佳，
  或自訂 10 到 100）、更新率上限（15、30、60 fps）與編碼偏好（自動、VP9、H.264、AV1，只列這個瀏覽器解得了、受控端也編得出來的）；
  改了立刻生效、重新連線沿用，瀏覽器只記這三個選項。多人同時看同一台時，畫質以最後設定的為準（選單上有說明）。工具列的小字顯示延遲、
  位元率、瀏覽器每秒解出的張數與目前的編碼。
- **相容 RustDesk 的網頁連線：檔案傳輸。** 另外一條連線，用來在瀏覽器裡傳檔案：IP 頁 RustDesk 分割按鈕的 ▾ 選單多了
  **檔案傳輸**（新分頁 `/rustdesk/:id/files`）。只有 RustDesk 伺服器設定的 **允許網頁檔案傳輸** 打開（預設關；migration 0183
  新增，連同上傳上限：預設單檔 2048 MB、單次 10240 MB）而且使用者有 RustDesk 連線權限時才出現。沿用同一個票證（`kind: "file"`，
  設定沒開時回 `409 rd_file_disabled`）與只轉送密文的中繼，登入時填 `file_transfer`。畫面可以瀏覽資料夾（Windows 在最上層列出
  磁碟機，可以顯示隱藏檔）、上傳（選檔或拖放；受控端已有同名檔案時問要覆蓋還是略過，可以套用到其餘的）、下載單一檔案（小檔在
  記憶體組好再存，大檔在瀏覽器支援時邊收邊寫進磁碟，不支援時分段寫入）、新增資料夾、改名與刪除（資料夾連同內容要再確認一次）。
  一次傳一個，其他的在佇列裡排隊，看得到進度、可以取消；不做續傳。檔案動作記進稽核 `rustdesk.file_download`、
  `rustdesk.file_upload`、`rustdesk.file_delete`、`rustdesk.file_rename`、`rustdesk.file_mkdir`，並標明是瀏覽器回報的（後端
  看不到檔案內容）：只收這幾種動作，路徑截到 512 個字元，大小要是整數，每條連線限流。受控端沒開檔案傳輸權限、或設定成只能
  由受控端傳出時，畫面有翻譯的說明。
- **用本機的 RustDesk 客戶端軟體開啟也留稽核**：連線本身在使用者電腦上的客戶端與對方之間、不經過 jt-ipam，以前完全沒有紀錄；現在按下去時記一筆 `rustdesk.local_client_open`（誰、何時、哪個 RustDesk ID），「調查」的遠端連線記錄會列出「RustDesk 本機客戶端」。新端點 `POST /api/v1/addresses/{id}/rustdesk/local-open`（權限同 IP 詳細資料的連線網址）。
- **調查會收齊每個整合對這個位址知道的事。** 除了主機名稱、OS、Wazuh、ARP 與異動記錄，檔案多了：設備識別（類型、型號、OS，
  類型是依什麼決定的，例如 `wazuh:windows`、`librenms:…`、`hostname:…`，網卡廠牌與 MAC 是不是隨機位址）、LibreNMS 除了裝置
  關聯也依 primary IP 找、Zabbix 主機、OCS 盤點（OS、資產標籤、硬體、備註）、RustDesk 裝置（上線、OS、回報的主機名稱與使用者、
  對應狀態、Key 錯誤）、對到的 Proxmox/ESXi 虛擬機或容器（MAC 要對得上）、DHCP 固定分配、各 DHCP 整合的租約與是否在發放範圍內、
  這張網卡出現在哪台交換器的哪個埠（LibreNMS 與 MikroTik 的 MAC 表）、防火牆的 ARP/VPN/租約證據，以及各來源最後出現與上線判定。
  全域讀取的帳號另外看得到 OPNsense 以外 FortiGate、Palo Alto、pfSense、MikroTik 涵蓋這個位址的別名、位址物件與規則，以及觀測到
  發出這個位址的 DHCP 回應；管理員另外看得到最近一次 IP 探測、未處理的異常與 AI 巡檢發現，以及稽核記錄裡最近 10 次主控台連線
  （誰、何時、從哪裡）。沒有資料的段落不顯示，某個整合壞了或沒設定只會讓它自己那一段空著，每段最多 20 筆，四種匯出格式都包含
  新段落。矛盾清單改由後端計算（`conflicts`），畫面、匯出與 AI 判讀用的是同一份：主機名稱只差大小寫、結尾的點，或短名稱對上
  FQDN（`win11-desk-01`、`win11-desk-01.`、`WIN11-DESK-01`）不再被說成不一致；DHCP 固定分配綁的 MAC 跟目前用這個位址的不同時會列出來。
  AI 判讀收到的是精簡版（清單有上限、拿掉內部識別碼），檔案變大也不會超過模型的上下文長度；有 DHCP 租約又是隨機 MAC 時會告訴
  模型位址與 MAC 換掉是常態。IP 詳細資料的防火牆區塊現在找得到以位址物件引用（同一欄寫好幾個也算）的 FortiGate 與 Palo Alto
  政策，並列出那些位址物件。MCP 工具 `check_ip_exposure` 改讀檔案裡正確的防火牆規則與主機名稱（以前永遠是空的）。
- **RustDesk：從 RustDesk 伺服器刪除舊註冊。** hbbs 永遠留著每一個註冊過的 ID（重灌、換電腦、測試機都會留下一筆），開源版又沒有
  管理 API 可以刪，所以由 RustDesk 主機上的專用 RustDesk 代理（1.2.0，會自我更新）代為刪除。兩邊都要同意：伺服器設定的
  **允許刪除舊註冊**（預設關），以及 RustDesk 主機的管理員以 `--allow-delete`（或 `JT_RD_ALLOW_DELETE=1`）重新執行安裝指令
  （沿用既有設定，不必再貼一次金鑰）。這時 systemd unit 才讓 hbbs 目錄對代理可寫（SQLite 要在旁邊建立日誌檔），私鑰檔
  `id_ed25519` 對代理完全不可見，其餘加固照舊；沒帶旗標時 unit 跟以前一樣是唯讀，不帶旗標重新執行也會變回唯讀。代理每次輪詢
  回報 `capabilities.delete`（做不到時附原因），「測試」多一項寫入權限檢查（唯讀是預設值，不算錯誤）。「裝置」頁籤可以勾選
  離線的裝置（也可以「全選符合條件」，最多 500 個；新增 **從未上線** 篩選），確認視窗說明要刪幾個、上線中的會略過、客戶端之後
  再上線會自己重新註冊。代理每次輪詢最多取走 200 筆，刪之前再問一次 hbbs、上線中的略過，只在同一個交易裡刪 `peer` 表中 ID 相符
  的列（busy timeout 10 秒），回報已刪除 / 略過（上線中）/ 找不到 / 失敗。jt-ipam 立刻把刪掉的裝置從清單拿掉、要代理馬上重讀一次，
  並留下刪除紀錄。超過一天沒被取走的請求算失敗，關掉設定時等待中的一併取消。稽核記錄 `rustdesk.peer_delete_requested`
  （誰要求、哪些 ID）與 `rustdesk.peer_deleted`。hbbs 這次啟動後見過的裝置還留在它的記憶體裡，照樣可以連線，要等 hbbs 重新啟動
  後再上線才會重新出現在清單中。migration 0182。
- **設備類型會參考 IPAM 已知的事實**（以正式環境一個 /24 的全段探測比對驗證）。寫進 IP 記錄的類型依序取：裝置記錄的類型
  （防火牆、路由器、交換器、AP、儲存、IPMI/PDU/UPS；籠統的 server/other 不算）、LibreNMS 自己的分類（firewall、wireless、
  printer、storage、power；network 依 OS 分成路由器或交換器；Proxmox/ESXi 主機是虛擬化主機）、電腦上的代理（Wazuh、RustDesk、
  OCS：裝得了代理就是一般電腦，作業系統以代理回報為準）、虛擬化平台（虛擬機與容器不會是交換器、AP、印表機、攝影機或實體虛擬化
  主機），最後才是埠號與指紋的推測。事實要新鮮：代理超過 7 天沒回報不算；虛擬機網卡的 MAC 跟這個 IP 現在的 MAC 不同就不是它
  （DHCP 位址換給了 iPhone，卻顯示成 Windows 虛擬機）。探測頁會講出 IP 記錄最後採用的類型與依據。新增類型 **手機／平板**（`mobile`）。
- 探測規則：從網頁介面認出 OPNsense、pfSense、FortiGate 等防火牆與 MikroTik、OpenWrt、DrayTek 等路由器；xrdp、Samba、版本字串裡的
  Linux 發行版代表 Linux 主機而不是 Windows（作業系統確定是 Linux／BSD／macOS 時，Samba AD DC 的「Microsoft Windows RPC」與反向代理
  轉出的 IIS 標頭也不算）；iOS 裝置（62078 埠）與手機的指紋判成手機；網卡廠牌（MAC 的 OUI）與設備廠牌分開顯示，
  Mac 接 CalDigit 擴充座不會再寫成「CalDigit」。
- **設備類型的規則涵蓋所有網路，不只當初拿來校正的那一個。** 探測與定期 OS 偵測改用通用的知識表
  （`backend/app/services/device_kind_knowledge.py`）判讀證據：來源是 nmap（OS 指紋的全部設備類別與服務探針的全部 `d/` 類別）、
  Recog（全部 117 個設備值）、Wireshark 的 OUI 清單（327 家只做一種東西的廠牌、64 家絕不單獨採用的混合廠牌、虛擬網卡的 MAC 前綴），
  加上 108 條產品、banner、網頁標題、Server 標頭的樣式，104 個埠的特徵與 23 種主機名稱慣例；每一條都附上 jt-ipam 自己的判斷與理由。
  證據的先後：服務自己講的話（產品字樣逐欄比對，以及 Recog）、nmap 對比中服務附的設備類別、開著的埠、TCP/IP 指紋的類別，最後才是
  網卡廠牌。長得像設備的軟體不再讓主機變成設備（CUPS、node_exporter、Plex、UniFi Network 與 Omada 控制器、Blue Iris 或 Frigate
  這類錄影軟體、PowerChute），一個欄位裡的排除條件也不會蓋掉另一個欄位講出的產品。新認得的設備：攝影機與 NVR（Hikvision、Dahua、
  Axis、Hanwha、Uniview…）、IP 電話與對講機（Yealink、Polycom、Grandstream、snom…）、UPS 與 PDU 的網路卡、NAS（Synology、QNAP、
  TrueNAS…）、防火牆（FortiGate、Sophos、Palo Alto、Check Point…）、AP 與控制器（Aruba、Ruckus、UniFi、Omada）、各大品牌的印表機、
  ESXi 與 XCP-ng 主機、BMC（iDRAC、iLO、XCC）、PLC 與樓宇自動化（102 埠的 Siemens S7、EtherNet/IP、BACnet）、串流播放器與喇叭
  （8060 的 Roku、1400 的 Sonos）。廠牌專屬協定的埠只在網卡廠牌沒有講出別種設備時才算（ATOM Cam 攝影機也開著 Kasa 插座的 9999）。
  Windows 的指紋判成 `windows`，嵌入式系統的指紋（lwIP、VxWorks、NetBSD）不再判成伺服器，Recog 的「Security Appliance」不再當成
  防火牆。主機名稱：只看 DNS 名稱的第一段（`*.cam.ac.uk` 不是攝影機），伺服器角色的字眼否決設備類（`nvr-server`、`camera-archive-01`
  是伺服器），Windows 的預設名稱（`DESKTOP-XXXXXXX`、`LAPTOP-`、`WIN-`）是 Windows，已經知道跑 Windows 或 macOS 的主機不會因為
  名稱變成印表機或攝影機。
- **設備類型第二輪對抗式驗證（兩個網段 105 個 IP）後的通用規則。**
  - TCP/IP 指紋的「general purpose」只代表 Linux/BSD 核心，路由器、AP、IoT 閘道也長這樣：要看得到一般主機的正面證據（OpenSSH、
    發行版字樣、Samba、xrdp/遠端桌面、資料庫等伺服器服務）才判伺服器；同一台有 BusyBox、Dropbear、GoAhead 這類嵌入式軟體就不算。
    沒有證據時是「不明」，不再猜伺服器。
  - 嵌入式設備開著 3517/tcp（802.11 IAPP，AP 之間的漫遊協定）判成無線 AP。
  - 多產品線的廠牌只看網卡或沒有型號時不判：DrayTek 的路由器、VigorAP、VigorSwitch 用同一批 OUI，LibreNMS 也都是 `draytek`，
    改看型號（Vigor2927 是路由器、VigorAP 是 AP、VigorSwitch 是交換器）。
  - 8006 只認得埠號時，同時收信（25/26，Proxmox Mail Gateway）或開著 8443（Proxmox Datacenter Manager）就不是虛擬化主機。
  - TP-Link Tapo/Kasa 新款韌體的網頁標頭 `SHIP 2.0` 判成智慧家庭設備；專用設備同時串流 RTSP（554）就是攝影機。
  - 62078 加上 AirPlay（7000）是 Apple TV/HomePod（影音設備），只有 62078 才是手機。
  - 「作業系統不是 Windows」先看 TCP/IP 堆疊：Windows 桌機用 Docker Desktop 發布 Ubuntu 容器時，SSH 寫 Ubuntu 也照樣是 Windows。
  - 指紋只給得出核心範圍（Linux 2.6.32）時，作業系統改顯示服務版本字串講出的發行版（`Debian 5+deb11u3` → Debian Linux 11）。
  - 主機名稱：型號字（P105、HS300）要網卡廠牌相符才算；同時講出兩種類型的名稱（voip-router-2）由信心高的決定，一樣高就不猜；
    拿掉 `smart-gw`（gw 多半是預設閘道）。手機的依據改寫實際採用的 iOS 候選。
  - 虛擬機/容器不看 LibreNMS 的硬體型號（LXC 的是宿主的）；PVE 節點的依據寫 `virt:pve-node`。
- **掃描代理 1.17.2** 回報 nmap 怎麼認出每個服務（每個埠的 `method`、`conf`、`devicetype`；舊伺服器會忽略）。nmap 只是照埠號表
  寫出的服務名稱（`method="table"`，例如 9100 的 `jetdirect`、445 的 `microsoft-ds`）現在只代表「埠開著」，不算認出了服務；
  nmap 對比中服務附的設備類別會當成證據。
- **RustDesk：找出 Key 設錯的客戶端。** Key 跟伺服器不同的 RustDesk 客戶端照樣能註冊（顯示「就緒」）、照樣回報，
  同一區網也能直接連線；只有走中繼時被 hbbr 拒絕，而網頁連線一定走中繼，看起來就像網頁連線壞了（2026-10-05 實機：兩個字母
  大小寫顛倒）。RustDesk 代理（1.1.0，會自我更新）現在增量讀 hbbr／hbbs 的日誌（官方 deb 的 `/var/log/rustdesk-server/`，
  可用 `JT_RD_LOG_DIR` 指定；處理 copytruncate 輪替；第一次只回頭看最後 256 KB），隨每 10 秒的輪詢送出「哪些 IP 因為 Key
  被拒、哪些 IP 通過中繼」，依 IP 彙總、不含日誌原文。jt-ipam 只記在那個 IP 唯一的裝置上（NAT 後面好幾台共用 IP 時不猜），
  之後通過中繼就清掉。伺服器列顯示「Key 錯誤 N」（點一下列出那些裝置），裝置清單會標出來、可以篩選，IP 頁與裝置頁說明被拒
  的時間與修法，網頁連線因此逾時時直接說明原因（`rd_peer_key_mismatch`），不再重來一次。「測試」多一項檢查日誌讀不讀得到。
  migration 0181。
- **RustDesk 網頁連線顯示遠端游標。** 畫面上的本地游標換成受控端的游標形狀（文字游標、調整大小的箭頭等），跟著畫面縮放、
  最大 128x128，對方隱藏游標時本地游標也隱藏；受控端的畫面本身已經畫了游標時維持一般游標，不會同時看到兩個。受控端那邊有人
  移動游標時，畫面上會標出它的位置（自己一動滑鼠，或 3 秒沒有新的位置就收起）。游標圖是 zstd 壓縮過的，在瀏覽器裡用 `fzstd`
  （MIT 授權，新增的前端相依套件）解壓：尺寸不在 1 到 256 像素之間、長度不符、解壓後會超過 256x256x4 bytes 的都丟掉，連線不受
  影響；不管壓縮資料宣告多大，解壓都只配置游標需要的記憶體。最多快取 64 個形狀，斷線、重新連線、換螢幕時清掉。
- **相容 RustDesk 的網頁連線：雙向剪貼簿（純文字）。** 工具列新增「剪貼簿」開關（預設開，唯讀檢視時一律關），登入時依開關設定
  `disable_clipboard`，連線中也能切換。對方複製的內容會以純文字寫進瀏覽器的剪貼簿（只有 HTML 時轉成純文字，瀏覽器允許時一併寫入
  HTML；分頁沒有焦點、瀏覽器拒絕寫入時，畫面上出現提示，按一下就複製）。在畫面上按 Ctrl+V 會先送出本機剪貼簿、之後才送按鍵，
  對方貼上的就是新的內容；控制端是 Mac 時也可以按 Cmd+V，送給對方的是 Ctrl+V（對方也是 Mac 時照送 Cmd+V）。相同的內容不重送。
  **傳送文字**可以把輸入或貼上的文字直接放進對方的剪貼簿、不按任何鍵，給不讓網頁讀剪貼簿的瀏覽器用。兩個方向的文字上限都是 1 MB；
  對方送來的 zstd 內容解壓上限 1 MB，解壓前先檢查 frame 標頭，不會先配置大量記憶體（前端新相依套件 `fzstd`，MIT，純 JavaScript，
  因為 CSP 不允許 WebAssembly）。送給對方的文字不壓縮（找不到合適的純 JavaScript zstd 壓縮器；對方接受未壓縮的內容）。
  關閉開關後兩個方向都停止；對方仍會寫入收到的內容，所以由瀏覽器自己停止送出。
- **RustDesk 網頁連線意外中斷後會自己重新連線。** 已經登入的連線，受控端沒說原因就結束（例如 Linux 受控端停在 GDM 登入畫面，
  從網頁連線登入後切到新的桌面工作階段）、瀏覽器與 jt-ipam 的 WebSocket 意外關閉、或中繼與網路出錯時，畫面不再停在「連線已中斷」，
  改成「連線中斷」加上倒數（「N 秒後自動重新連線（第 k 次，共 8 次）」），提供「立即重連」與「取消」，依序在 1、2、3、5、5、10、10、
  15 秒後重試。每一次都是完整的新連線（新票證、重新配對、新的登入 challenge 與雜湊）；受控端還沒上線、中繼失敗、jt-ipam 正在重新啟動，
  或受控端程式剛啟動、登入回錯誤（例如「connection refused」）時接著試下一次，8 次都失敗才顯示錯誤（帶最後一次的原因）。重連途中只有
  需要使用者處理或重試也不會好的登入回覆才停止（密碼錯誤、兩步驟驗證、No Password Access、錯誤次數限制、「Desktop」開頭的回覆、
  不支援的顯示環境、含「not allowed」的）；第一次手動連線的登入錯誤照舊直接顯示。受控端在送出登入 challenge 之前就拒絕的兩種情況
  （「Your ip is blocked by the peer」：jt-ipam 伺服器不在受控端的 IP 允許清單；「The main window is not open」：受控端設定成主視窗
  開著才接受）也會立刻停止重連並顯示原因，不會試滿 8 次。使用者自己中斷或離開頁面、受控端說明了原因、從來沒登入成功、或重試也
  不會好的錯誤（權限不足、金鑰不符、瀏覽器不支援的畫面格式）都不重連；重連時對方回密碼錯誤、要兩步驟驗證或錯誤次數限制，就停下來
  照一般流程處理。手動輸入的密碼只留在這個頁面的記憶體裡供重連使用，中斷、取消、重試用完或離開頁面時清掉，不會寫進瀏覽器的儲存空間；
  已存的密碼每次重連都由後端重新算這一次的登入雜湊，自動重連成功不會再存一次密碼。唯讀檢視與剪貼簿開關沿用當下的設定。
  受控端在任何平台切換工作階段時（Windows 登出、切換使用者、RDP 搶走主控台；Linux 各種桌面管理器，X11 與 Wayland 都一樣；
  macOS 登入視窗）都是直接結束連線，所以全部適用。同一個頁面的每一次連線都用同一個 `session_id` 與 `my_name`，受控端程式沒有
  重新啟動時會沿用之前的登入；打算重連時一律不送 `close_reason`；重連時密碼被拒會提示受控端的一次性密碼可能已更換；等對方同意
  卻收到「No Password Access」時提示受控端在登入畫面，並在同一條連線請使用者輸入密碼；「Wayland login screen is not supported」
  停止重連並說明受控端要怎麼處理（RustDesk 文件連結只當文字顯示）；受控端送來的訊息方塊（例如 Wayland 要受控端那邊的人選擇
  分享的畫面）照常顯示，畫面繼續等待。
- **RustDesk 網頁連線：Windows 工作階段選擇。** 已安裝的 Windows 受控端上同時有一個以上的工作階段（例如主控台加 RDP）時，
  登入時會送工作階段清單，控制端選好（`Misc.selected_sid`）之前不送畫面。只有一個工作階段、或之前選過的正好是目前的那個時，
  畫面直接送出；否則列出工作階段、標出並預設選目前的那個。選了別的工作階段時，受控端會切換過去並中斷連線，畫面自動重新連線，
  受控端目前的工作階段變成剛選的那個時直接送出、不再詢問。選擇只記在這個頁面的記憶體裡。
- **RustDesk 網頁連線：登入沒有桌面的 Linux 受控端。** RustDesk 1.4.x 的 Linux 受控端開了「允許無桌面連線」、又沒有人登入時，
  會回「Desktop session not ready」一類的訊息；畫面改成請使用者輸入作業系統帳號密碼（受控端說 RustDesk 密碼是空的或錯的時，
  RustDesk 密碼也要），在同一條連線帶 `os_login` 再登入一次，沒有重輸 RustDesk 密碼時沿用剛才送出的登入雜湊。「Desktop xsession
  failed」會再問一次；「another user login」、「xorg not found」、「Desktop none」結束並說明原因。作業系統帳號密碼只放在加密的
  登入訊息裡，不儲存、不寫進日誌，重新連線時也不會自動重送。這條路上 RustDesk 密碼錯（「password wrong」）跟「Wrong Password」
  一樣計入 jt-ipam 的登入失敗次數限制；第一個提示（「password empty」）不算。
- **更多頁面有「設備類型」欄**：連線管理（預設顯示）、Wazuh 與 OCS 的「未裝 Agent 的 IP」（預設顯示，伺服器端可用
  `sort=device_kind` 排序，API 每筆另帶 `device_kind`、`device_model`）、異常偵測（「類型或 OS 突變」預設顯示，其他以 IP 為列的類別可勾選）、
  對外開放服務、RustDesk 的裝置頁籤（對應 IP 的類型，伺服器端排序）。各頁共用同一個欄位定義，和其他欄位一樣可以挑選、排序、匯出。
- **RustDesk Server（開源版）整合（Beta），使用專用代理。** 開源版沒有管理 API，改由 RustDesk 主機上一支小型的**專用 RustDesk 代理**
  （`agent/jt_ipam_rustdesk_agent.py`，只用標準函式庫；不是掃描代理）負責。在 jt-ipam 的「整合 RustDesk」新增伺服器時，會產生這台
  伺服器專用的代理金鑰與一行安裝指令（`/api/v1/rustdesk/agent/installer.sh`）：systemd 服務 `jt-ipam-rustdesk-agent`、程式在
  `/opt/jt-ipam-rustdesk-agent/`、設定 `/etc/jt-ipam-rustdesk-agent.env`（只有 root 能讀）。服務以 hbbs 工作目錄的擁有者身分執行，
  那個目錄以唯讀方式掛載、不給任何特權、系統唯讀；代理會自動更新。代理每 10 秒輪詢一次，所以頁面上的**測試**（代理在主機上逐項檢查
  資料庫、公鑰、hbbs 版本、線上狀態查詢與客戶端回報接收端，逐項回報結果）與**立即同步**幾秒內就有回應。金鑰只存雜湊做認證，另加密儲存
  以便再看到安裝指令；檢視與換新金鑰都留稽核，金鑰只能寫自己那台伺服器的資料。代理唯讀讀取 hbbs 的資料庫（裝置 ID、首次註冊時間、
  登記 IP；公鑰與 UUID 欄位不讀，私鑰檔絕不開啟），再向 hbbs 查哪些 ID 上線（`OnlineRequest`，連主機自己的網卡位址，因為 hbbs
  把來自 loopback 的連線當成文字管理指令）。頁面照 Wazuh 整合頁：**RustDesk 伺服器**（代理狀態、主機與版本、接收端狀態；編輯／測試／
  立即同步／安裝指令在固定於右側的操作欄）、**裝置**（搜尋、上線篩選、對應狀態、匯出）、**連線稽核**三個頁籤。ID 只在證據明確時才對應到
  IP 記錄（見下一項）；IP 頁顯示 RustDesk ID 與上線狀態，有遠端主控台權限的人另有「RustDesk」按鈕，用
  `rustdesk://connect/<ID>@<伺服器>?key=<公鑰>` 叫出電腦上的客戶端（網址不含密碼）。資料庫讀不到不會清掉清單、查不到上線狀態時保留
  上一次的、hbbs 刪掉的裝置這裡跟著刪、代理沒回報會發健康告警。AI 工具 `list_rustdesk_peers`（管理員，可帶 `subnet_cidr`）；
  `get_ip_detail` 會帶 RustDesk ID。API：`/api/v1/rustdesk/servers`（另有 `/peers`、`/audit`、`/test`、`/sync-now`、`/agent-key`、
  `/rotate-agent-key`），代理協定 `/api/v1/rustdesk/agent/{poll,report,events,test-result}`。
- **RustDesk 連線稽核、客戶端主機名稱／OS 與暴力破解告警。** 開源版伺服器不記錄誰連了誰，但開源版客戶端會自己把這些回報給
  「API 伺服器」，而這個設定沒填時，就送到 ID 伺服器的 21114 埠。開啟「接收客戶端回報」（預設開）後，RustDesk 代理在那裡接收，
  **不用修改任何客戶端設定**：心跳、主機名稱／OS／使用者、連線稽核（建立；驗證通過，含對方 ID、名稱、IP 與類型；結束）、檔案傳輸、
  告警（一分鐘密碼錯 6 次、累計超過 30 次、允許清單違規）與控制端備註。每筆回報的 uuid 都在 RustDesk 主機上和 hbbs 資料庫比對
  （偽造的丟掉並計數；uuid 不離開那台主機），回應絕不推送設定或中斷連線，接收端也有本文大小、時間、連線數與頻率限制；聽不了埠
  （被占用）時頁面上會顯示原因。告警發 `rustdesk.alarm` 通知（同一台同一類 10 分鐘一次）。ID 對應到 IP 用多個訊號比對：心跳的來源位址
  （內網客戶端直連代理，是當下的真實位址）、登記 IP、主機名稱。主機名稱和 IP 記錄不同時，只有在「只剩登記 IP 可以判斷」的情況下才不關聯
  （位址已經換了主人）；心跳剛從那個位址送來就以位址為準（只是 IP 記錄寫的名稱不一樣）。只有名稱相符則只當建議。客戶端回報的主機名稱也成為
  IP 記錄的**主機名稱來源**之一（`rustdesk`，預設排最後，只補其他來源都沒有名稱的 IP；localhost、ubuntu 這類預設名不收；
  裝置不再對應或刪掉伺服器時收回）。
  接收端只依規格實作（`docs/SPEC_RUSTDESK_API_zh-TW.md`），沒有參考 RustDesk 或任何第三方 API 伺服器的原始碼。稽核保留 400 天。
  AI 工具 `list_rustdesk_audit`（管理員）。
- **RustDesk 連線按鈕改成逐 IP 開啟**，比照 SSH／RDP／VNC：IP 編輯表單的「啟用 RustDesk 連線」（只有這個 IP 已對應到 RustDesk 裝置時才出現；
  migration 0179，預設關閉，升級後只有開啟的 IP 才有按鈕）。按鈕右上角標示「本機」，因為它開啟的是操作者電腦上的 RustDesk 客戶端。IP 頁的
  RustDesk 列只留 ID（附複製按鈕）、伺服器、登入帳號、OS 與客戶端版本；最後心跳移到「各來源最後出現」，主機名稱在「主機名稱來源」。
  RustDesk 頁的表格不再把多個值擠在同一格（IP 與主機名稱、代理主機／IP／版本、對方 ID／名稱／IP 各自一欄），每一欄都能排序（裝置與
  稽核由伺服器排序）、都能選擇顯示與否，複製按鈕滑過會有效果。
- 主控台（SSH、SFTP、RDP、VNC）的連線表單顯示**連線路徑**：直連、經由哪台跳板或哪台掃描代理，以及設定在 IP 還是子網路上；
  走不通（跳板停用、金鑰未釘選、代理沒被允許中繼…）時，按連線之前就講原因。有編輯權限的人點「變更」會就地開視窗改這個 IP 的出口
  （與 IP 編輯視窗同一個選單），要整個子網路一起改可以直接開子網路的編輯視窗；只能直連時會直接講明。
  API：`GET /addresses/{id}/console-route`。不讓每次連線自己選直連或中繼：重疊網段選直連會連錯主機。
- **相容 RustDesk 的網頁連線（Beta，第一階段）**：在瀏覽器裡直接操作已對應到 IP 記錄的 RustDesk 裝置（畫面、鍵盤、滑鼠），
  不用在自己電腦上安裝 RustDesk。RustDesk 伺服器的設定多了「網頁連線」開關（預設關，migration 0180）、hbbs 位址（空白＝代理回報的
  來源位址）、中繼位址（空白＝hbbs 主機＋預設中繼埠）與傳輸方式（TCP 21116/21117，或 WebSocket 21118/21119）。開啟後，IP 頁的
  RustDesk 主按鈕改成在新分頁裡連線（沒有小標），旁邊保留帶「本機」小標的次要按鈕叫出電腦上的客戶端；連線管理頁也多了 RustDesk
  按鈕與篩選。jt-ipam 伺服器只負責會合（hbbs）與中繼（hbbr），之後只轉送密文：安全握手（金鑰交換 v0、secretbox）、密碼雜湊、登入
  （含兩步驟驗證、等待對方同意）、VP9/H.264/VP8/AV1 解碼（WebCodecs）與 map 模式的鍵盤（附錄 A 的按鍵代碼、CapsLock/NumLock 同步）
  全部在瀏覽器裡做，**輸入的密碼、雜湊與金鑰都不會到伺服器**（選擇記住密碼時例外，見「記住密碼」那一項）。不降級：hbbs 沒有簽受控端
  身分、簽章驗不過或受控端身分不符就中止：hbbs 要用金鑰檔啟動（官方 deb 的 `.env` 設 `KEY=_`），用 `-k <公鑰字串>` 啟動的
  hbbs 不會簽，網頁連線會被拒絕（疑難排解頁有說明）。後端連 hbbr 時會處理 hbbr 的同時到達競態：收到會合結果後稍等再連、被立刻關掉就用
  同一個 uuid 再連，10 秒還沒配對就從會合重來一次。安全：權限沿用遠端主控台
  （IP 要開 RustDesk 連線）、票證 30 秒單次、綁使用者、IP、伺服器與受控端 ID；後端只連這台伺服器設定的 hbbs/hbbr 位址（連線當下
  套用出站規則）；每次連線的開始與結束都留稽核（受控端 ID、傳輸方式、hbbs 給的中繼名稱與實際連的位址、結束原因、瀏覽器回報的登入
  結果）。受控端以 jt-ipam 伺服器的 IP 計算密碼錯誤次數、所有人共用，所以 jt-ipam 自己先擋：每人每台一分鐘 3 次、一天 10 次失敗
  （兩步驟驗證另計；`RUSTDESK_WEB_FAIL_PER_MINUTE`/`_PER_DAY` 可調），沒有回報結果卻一直送登入的連線也會被切斷。同時連線上限
  每人 3 條、全站 20 條（`RUSTDESK_WEB_MAX_SESSIONS`/`_PER_USER`）。nginx 的主控台 WebSocket location 加上 `rustdesk`（新安裝走範本、
  升級時 `jt-ipam.sh upgrade` 自動補上）；單則訊息最大 16 MB（關鍵影格可能超過 1 MB，前面有 WAF 的要放寬）。附可丟棄的測試靶
  `scripts/rustdesk-test-target/`（官方 hbbs/hbbr 與 Linux 受控端，只綁 127.0.0.1）。協定依自己撰寫的規格乾淨室實作，沒有參考 RustDesk
  或任何第三方網頁客戶端的原始碼。
- **拖拉調整欄位順序。** 所有有「欄位」按鈕的表格（50 個頁面、74 個欄位選單）都可以在選單裡抓住每一列左邊的把手拖拉，改變表格的欄位
  順序；把手也能用上下方向鍵移動，觸控螢幕也拖得動。順序依使用者、依表格存在可見欄位旁邊（同一份 `table_columns` 偏好、`<表格>:order`，
  存選單上全部欄位的順序、含隱藏的，隱藏後再勾回來會回到原本排好的位置）。之後版本新增的欄位、勾選欄、固定在左右兩側的欄位，以及不在
  選單裡的欄位（例如操作欄）都留在頁面原本的位置；匯出跟著畫面上的順序；「還原預設值」連順序一起還原。沒有調整過順序的表格與以前完全
  一樣。子網路、機房與地點、NAT、連線管理的欄位選單改成與表格相同的順序。
- **RustDesk 網頁連線：記住密碼。** 打開「記住密碼」、登入成功之後，密碼才存進個人的連線帳密金庫（用途 `rustdesk`，信封加密、
  綁定這個 IP；同一個 IP 再存一次會取代舊的；登入失敗不存）。之後開啟連線預設直接用已存的密碼、不必輸入：受控端送出 challenge 後，
  瀏覽器經由這條連線的 WebSocket 請後端計算（`login_assist`），後端解密後只回只對這一次 challenge 有效的雜湊，密碼與可以重複使用的
  第一段雜湊都不會到瀏覽器，瀏覽器只持有憑證 id（localStorage、sessionStorage 都不存）。後端依序檢查：中繼已配對而且還沒登入成功、
  每條連線最多 3 次、salt 與 challenge 是 1 到 64 個可列印 ASCII 字元、憑證是自己的、用途是 `rustdesk` 而且綁這個 IP、解密成功；
  任何一項不過都回失敗但不中斷連線，瀏覽器改請使用者輸入。每次使用都寫稽核 `rustdesk.saved_password_used`（RustDesk ID、憑證 id，
  不含任何密碼或雜湊），並更新憑證的上次使用時間。受控端拒絕已存的密碼（對方改過密碼）時，畫面顯示已失效、不會自動重試，並提供
  刪除或記住新密碼；用已存密碼登入失敗與手動輸入一樣計入錯誤次數限制。連線表單的版面與行為照 VNC 主控台：第一列「已存密碼」
  下拉（預設選已存的那筆；選「使用其他密碼（手動輸入）」或清掉就改成自己輸入），旁邊是刪除鈕；接著是密碼、唯讀檢視與「記住密碼」
  開關（可以取名），下方同樣的說明框。票證回應多了
  `has_saved_password`；金庫接受 `protocol=rustdesk`（只有密碼、帳號可以空白、一定要帶 `target_ip_id`，否則回
  `cred_target_required`）。新的錯誤代碼 `rd_saved_password_unavailable`、`rd_saved_password_decrypt`、
  `rd_saved_password_rejected`、`rd_login_assist_limit`。不需要資料庫遷移。

### 變更
- 改用包容性用語：畫面、後端訊息、程式註解與文件裡的允許與封鎖用的清單，一律寫「允許清單／封鎖清單」（英文 allowlist/denylist，日文 許可リスト/拒否リスト），例如 PVE 防火牆的防護狀態「允許清單」、RustDesk 告警「來源 IP 不在允許清單」；外部系統的原文照抄（TigerVNC 日誌的 `blacklisted`）。有守門測試。
- IP 詳細資料「各來源最後出現」的欄名「距今」改成「多久以前」（英文 How long ago）。
- **跳板主機移到「掃描代理」頁的頁籤**「SSH 跳板主機（無代理的站台）」，左側選單不再有獨立一項；舊網址 `/jump-hosts` 自動轉過來。
- **安裝/升級：建置前端改用 Node.js 22 LTS**（Node 20 已在 2026-04-30 停止支援）。全新安裝會裝 NodeSource 22；
  `upgrade` 會在資料庫 migration 之前自動把既有的 Node 20（或任何比 22 舊的版本）換成 22，不需手動。升級時裝不起來 22
  （連不到 deb.nodesource.com、走代理、apt 衝突）就沿用既有的 Node 20 以上版本建置、照常完成並印出警告框，`doctor`
  也會持續提醒；連 20 都沒有則在動到資料庫之前停下來。全新安裝裝不起來 22 會停下來，並說明怎麼手動裝。執行 `sudo`
  的使用者若有 nvm 的 Node 22 會直接沿用，較舊的 nvm Node 不採用（這段查找以前其實從沒找到過）。CI、`.nvmrc` 與
  `engines` 都改成 22。
- 開發：CI 的 runner 固定為 Ubuntu 24.04（`ubuntu-latest` 10/19 起換成 26.04），另外每次在 26.04 試跑一份（失敗不擋）；
  GitHub Actions 升到原生 Node 24 的版本。相依套件弱點的豁免清單加上守門測試（一定要有到期日、package.json 的忽略要登記）。
- 開發：發版用的 e2e 改由 `frontend/e2e/run-release.sh` 跑：一般的 spec 平行，會改全站設定的 spec（登記在
  `e2e/global-state-specs.txt`）之後依序跑；切換語言的 spec 改用臨時帳號，不再把共用 admin 切成日文。

### 修正
- **IP 記錄的 MAC 不會再卡在上一台**：來源不明的舊 MAC（舊資料、匯入）以前被當成「可能是人工輸入」而永遠不更新，DHCP 位址換給另一台電腦後，掃描代理、防火牆 ARP、租約都看到新的 MAC，IP 頁卻一直顯示上一台的廠牌，也沒有異動記錄。現在來源不明的 MAC 優先序最低，任何來源看到新的 MAC 就更新並記一筆「MAC 變更」；值本來就對的只補記來源。在 IP 編輯畫面改過的 MAC 仍標記為手動、最優先，不受影響；透過 phpIPAM 相容 API 寫入的 MAC 也改標為手動。
- **IP 換了一台設備，上一台的名稱不再掛著**：MAC 換成另一台時，上一台自己報的主機名稱（NetBIOS、mDNS、Wazuh、OCS、RustDesk）一併清掉，再依優先序重算，不必等它們自己過期（以前 NetBIOS 的舊名稱會一直留在「主機名稱來源」裡）。DNS、防火牆、DHCP 這類跟著位址走的來源不受影響。第一次填入 MAC 不算換設備。
- IP 詳細資料的「主機名稱來源」：「手動」可以按 × 刪除（先確認，刪完依優先序重算），換了設備後舊的手動名稱不必再到編輯畫面清空；滑過每個來源會顯示最後回報時間。其他來源仍然只能看不能刪（刪了下次同步又會回來）。
- **同一個 IP 被回報好幾個 MAC 時不再每輪來回換**：LibreNMS 裡好幾台設備各回一個 MAC（某台的 ARP 快取沒老化、還留著上一台）、Proxmox 兩台 guest 設了同一個 IP、防火牆同一批資料裡同一個 IP 有兩個 MAC，以前照回報順序一筆一筆套用，MAC 在同一輪、每一輪都來回換，異動記錄一直增加。現在每個 IP 每輪只決定一次：取回報最多的 MAC，目前的 MAC 也在其中就不動，分不出來就不換。換回 24 小時內這個 IP 用過的 MAC（雙網卡主機的 ARP flux、兩台 VM 共用 IP）視為同一批設備輪流出現，不會清掉設備回報的名稱。
- IP 編輯畫面的裝置欄：同一台裝置不再同時出現「關聯相符的裝置」與「關聯到既有裝置」兩個按鈕。主機名稱沒改時以系統建議為準（它還比對 MAC、連接埠，也會一併處理同名的 IP）；主機名稱改了還沒存時，改用新名稱比對。
- RustDesk 網頁連線：延遲、位元率、每秒張數、編碼移到工具列下方獨立一行，視窗不夠寬時不會再把整排按鈕擠到第二行。
- 主控台（SSH、SFTP、RDP、VNC、noVNC、BMC、RustDesk 網頁連線）：還沒存過任何帳密時，表單上不再出現「已存帳密／已存密碼」那一列（以前照樣顯示，打開下拉只有「手動輸入」一項可選）。
- 連線管理：「欄位」選單裡的 MAC 與 MAC 廠商勾了沒有作用，一直顯示不出來。
- 虛擬化的表格：預設應該隱藏的欄位（虛擬機清單的 VMID 欄）一開始反而顯示，而且只要存過一次欄位選擇就再也勾不回來（「全部欄位」與
  「預設欄位」兩個參數寫反）。
- RustDesk 裝置頁籤在有兩台以上 RustDesk 伺服器時，上線篩選選了值卻改到對應狀態篩選（伺服器選單在清單載入後才出現，工具列裡
  沒有 key 的元件依位置被沿用，留著旁邊那個元件的事件處理）。工具列的元件都加上 key。
- 最後才用的網卡廠牌線索以前拿品牌字眼對 OUI 廠商名稱做子字串比對：「sonos」對到超音波儀器的 SonoSite、「arlo」對到
  Carlo Gavazzi、「bose」對到 Boser、「brother」對到 McKay Brothers，「dahua」只對得到一家秤的製造商；Dahua 自己的 OUI
  （`ZhejiangDahu`）、APC（`AmericanPowe`）、PlayStation（`SonyInteract`）反而從來對不到。現在廠商名稱要與已知的 manuf 短名稱或
  登記名稱完全相等，而且隨機（本機管理）的 MAC、虛擬網卡的 MAC 前綴、全零的 MAC 一律不拿來推類型。
- 主機名稱像某種設備的位址（例如 `printer-2f`）換給一台 Windows 電腦之後，類型仍停在那種設備，「設備類型或 OS 突變」因此從來
  報不出來；主機名稱不再蓋過 Windows 的判讀。
- vPro 電腦的 Intel AMT（623 埠加上 16992 到 16995 埠，或指紋是 Windows、macOS）不再判成伺服器的 BMC。
- 正式環境全段探測找出的誤判：OPNsense 防火牆被判成**印表機**（9100 埠的 Prometheus node_exporter，nmap 只照埠號寫 JetDirect；
  一般作業系統上沒認出產品的 9100 不再算印表機）；Proxmox Mail Gateway 容器被判成**虛擬化主機**（管理頁也在 8006；虛擬機、容器、
  Proxmox Mail Gateway/Backup Server 上只有這個埠號不再算）；Dyson 家電被判成 **HP 交換器**（指紋前幾名的設備類別互相矛盾，
  這種指紋不再拿來判類型與作業系統）；攝影機被判成**無線 AP**（指紋的廠牌跟網卡廠牌矛盾時不採用它的類別）；nmap 的「phone」
  曾被當成網路電話。手動探測說不出是什麼時，舊的推測不再留著；型號欄其實是網卡廠牌的舊值會清掉。
- RustDesk：舊註冊共用一個 IP 時全部標成「多台共用」；現在只算最近 7 天看過上線的 ID，舊註冊顯示「尚未看到上線」。代理欄
  只要頁面開著超過一分鐘就會顯示「離線」（畫面拿瀏覽器的時鐘去算舊資料）；改由後端判斷，伺服器表格在頁面可見時每 15 秒更新。
- 探測：沒認出產品的 515（LPD）在一般作業系統或網通設備上不再算印表機（路由器、NAS 分享 USB 印表機會開）；nmap 的「broadband router」
  算路由器；LibreNMS 的硬體型號優先於粗分的類型（VigorAP 即使裝置記錄寫路由器也是 AP，Synology RT/MR/WRX 是路由器而不是儲存）；
  主機名稱可以當最後的線索：手機、攝影機、智慧插座、印表機、AP、筆電、VoIP。
- IP 頁的 RustDesk：兩顆按鈕合成一顆分割按鈕，主鍵在網頁裡連線，▾ 裡是「用本機的 RustDesk 客戶端開啟」（照 Proxmox 主控台的樣式）；
  沒有網頁連線時維持一顆有「本機」小標的按鈕。裝置頁籤的登記 IP 與回報 IP 合成一欄上下兩行，作業系統不顯示組建號、平台放第二行，對應狀態併進狀態欄。
- 清單：從 IP 詳細資料按上一頁回到子網路的 IP 清單或 IP 位址清單時，會回到原本那一頁（頁碼與每頁筆數記在網址上）。
- **Mac 被判成攝影機。** macOS 的 AirPlay 接收器在 5000／7000 埠用 RTSP，以前只要有 RTSP 就判成攝影機，作業系統指紋
  明明寫 macOS 也一樣；探測結果現在會寫回 IP 記錄（定期偵測也會看 5000 埠），錯的類型就出現在 IP 頁。作業系統是 macOS、
  Windows、iOS 的主機，單憑 RTSP 不再算攝影機（明確認出攝影機產品的照算）；指紋說是這幾種一般電腦時，定期偵測也可以改掉
  先前的具體類型（嵌入式設備不會跑這些）；只有 Linux 指紋時仍然不能把攝影機改回伺服器。
- RustDesk 網頁連線：密碼欄位不再讓瀏覽器或密碼管理工具自動填入已儲存的密碼（`autocomplete=off` 擋不住 Chrome 填入
  jt-ipam 的登入密碼，而每次錯誤都會累計，太多次對方會封鎖 jt-ipam）。
- RustDesk 伺服器表格：公鑰只預覽前 5 個字（提示與複製鈕仍是完整公鑰）。
- **一台電腦兩張網卡時，「啟用 RustDesk 連線」看起來不見了。** RustDesk 只會對應到客戶端連線用的那個位址，另一個 IP
  原本完全沒有這個選項。現在同一台裝置的其他 IP 有 RustDesk 時，編輯這個 IP 會講清楚，並附上那個 IP 的連結（RustDesk ID、
  是否已啟用）。只認掛在同一台裝置上的 IP（主機名稱相同不算），使用者看不到的子網路不列。API 以 `rustdesk_elsewhere` 提供。
- RustDesk 網頁連線：中繼在時限內沒有配對成功時，訊息會點出最常見的原因：受控端 RustDesk 設定的 Key 跟伺服器不同。
  中繼伺服器會拒絕這種受控端，但同一區網內用 RustDesk 程式會直接連線、不經過中繼，照樣連得上，看起來就像網頁連線壞了。
- AI 助手的浮動按鈕會蓋住清單最後一列：操作欄固定在右側時，最後一列的「刪除」剛好在它底下，捲到底也一樣，
  點下去開的是 AI 助手。內容區底部現在會留出按鈕的空間（桌面與手機）。
- 升級：`node_modules` 是由別的 pnpm 版本建立時，`pnpm install` 會停在「要不要全部重裝」的互動提問，沒有終端機可以回答就當成否、
  什麼都沒裝，前端只要新增相依套件就 build 失敗。現在以非互動方式執行（`CI=true`）。
- **「探測」判斷正確了，IP 頁的設備類型還是錯的**（Foscam 攝影機顯示成「伺服器／電腦」）。探測結果以前只顯示在探測頁，
  現在會寫回 IP 記錄（類型、OS、廠牌型號）。定期偵測在沒開「連接埠」探測時只看六個埠，看不到攝影機的 RTSP 554，只剩 Linux 的
  TCP/IP 指紋；現在另外看幾個最能說明設備類型的埠（RTSP 554／8554、印表機 9100／631／515、SIP 5060、NAS 5000／5001、
  8080／8443、NVR 37777／34567；掃描代理 1.17.1）。只有 OS 指紋的定期結果不會再把具體的類型（攝影機、印表機…）改回一般伺服器，
  也就不會因此出現假的「類型突變」；服務、Recog、服務自報的 OS、虛擬化整合的證據，或 OS 家族改變，照樣可以改。
- **IP 編輯表單沒改主機名稱就儲存，主機名稱可能被清掉**：表單每次都會送「固定主機名稱來源」，伺服器只要看到這個欄位就重算主機名稱；
  沒有任何來源觀測的 IP（舊資料、匯入的）重算結果是空的，異動記錄還寫成「手動改成空白」。現在只有固定來源真的改了才重算。
- IP 詳細資料標題列的「固定分配」「DHCP」標籤改成和狀態標籤一樣有框線。
- IP 清單：位址後面的角色圖示（自動收錄、閘道、DHCP、固定分配的鎖頭）在子網路頁會溢出蓋到主機名稱欄（IP 欄太窄）。現在欄位加寬，
  放不下的圖示換到位址下一行，不會再蓋到旁邊。
- IP 頁的「主機名稱來源」標籤，OCS、RustDesk、Zabbix、Palo Alto、MikroTik、pfSense 顯示成原始代碼，現在顯示產品名稱。IP 表單裡
  「另有 N 筆 IP 用同一個主機名稱」的清單，IP、MAC、廠商黏在一起，現在分欄對齊。
- 儀表板機櫃卡片：機櫃名稱跟著各自的機櫃高度忽高忽低，現在對齊同一條線（機櫃仍然落地對齊）。機櫃圖例（儀表板與機櫃頁）顯示
  `patch_panel` 這類代碼，現在顯示翻譯後的裝置類型名稱。
- 深色模式：操作欄固定在右側的表格（憑證、掃描代理、使用者、裝置、RustDesk）會透出捲過去的欄位，按鈕疊在別的文字上。
  固定欄現在有不透明的底色，看起來與同一列其他欄一樣。
- **雙網卡主機被報成 IP 衝突**：兩個網段在同一個廣播網域時，兩張網卡都會回答這台主機每個位址的 ARP（Linux 預設
  `arp_ignore=0`），看起來就像兩台機器在搶同一個 IP。兩個 MAC 都屬於同一個裝置（登記在它的其他 IP 上、或是它的埠）時不再算
  衝突；多出第三台照樣會報。要在主機上根治，設定 `net.ipv4.conf.all.arp_ignore=1` 與 `net.ipv4.conf.all.arp_announce=2`。
- 裝置詳情與調查報告的 Wazuh 狀態直接顯示原始英文（`disconnected`），現在與 Wazuh 頁一樣顯示翻譯後的狀態；調查報告的 LibreNMS
  狀態也一併翻譯。

## [0.6.61] - 2026-10-04

### 新增
- 子網路頁的 IP 清單也可以選「設備類型」欄（以前只有「IP 位址」頁有），兩邊共用同一份顯示。
- IP 詳細資料「各來源最後出現」多了**上線判定**（計入且有效／計入但已過期／僅 ARP／不計入，依系統設定的採信來源與時限）
  與**代表什麼**兩欄，補上 Zabbix，標題可以點擊排序；手機上收成三欄、不會左右捲動。
- SFTP 上傳與下載顯示**速率與剩餘時間**（最近 5 秒的平均）；資料停了速率會往 0 掉並標「停住了」，不會一直掛著舊數字。
- 跳板主機頁多了「需求與設定」說明（新增視窗裡也打得開）：跳板要是什麼系統、網路條件、SSH 伺服器要允許本機轉發、
  不需要 root 與 shell、私鑰格式（不支援有密碼保護的私鑰）、主機金鑰釘選，以及在 Linux 上建立只供轉發帳號的範例
  （實測過：可以轉發，執行指令與互動登入都被拒）。頁首說明也補上「站台已有掃描代理就用中繼，不需要跳板」。

### 變更
- **移除 GraphQL 端點 `/graphql`**：前端沒有使用、API 手冊沒有寫，nginx 也從沒把它轉給後端（標準部署本來就連不到）；
  留著只是一份要手動與 REST 同步的權限判斷。外部整合請用 REST 或 MCP。新安裝不再裝 strawberry-graphql（已安裝的站台
  留在 venv 裡也不會被載入）。
- IP 詳細資料各區塊之間的間距加大。
- **小機器的後端 worker 數自動調整**：沒有指定 `UVICORN_WORKERS` 時，2 核或記憶體 ≤ 4.5 GB（含容器的記憶體上限）的機器開
  2 個 worker，其他維持 4 個。實測每個 worker 約 250 MB，4 GB 的機器開 4 個時，升級要 build 前端（峰值約 1.6 GB）就所剩無幾。
- **升級（與安裝）build 前端前先看可用記憶體**：不足 2 GB 時先暫停後端騰出空間（多停約一分鐘，升級本來就會重啟），還是不夠就
  提示加 swap；build 失敗時會把暫停的後端開回來，不會讓站台停在那裡。
- 硬體需求的說明改正：建議磁碟改 50 GB（README 與 INSTALL 原本不一致），CPU 說明改成實際吃資源的項目（embedding 是 LLM 伺服器
  算的，不在這台），並註明 4 GB 機器的行為與 RDP 主控台的用量。

### 修正
- **SFTP 上傳遇到同名檔案會直接覆蓋，中斷時還會把原檔刪掉**。以前一開檔就把同名檔清成 0 位元組、事前不問；上傳中斷時伺服器
  又刪掉目標路徑，原本的檔案等於整個不見。現在遇到同名先問「覆蓋／兩份都留／略過」（多檔時可套用到其餘），而且一律先寫到同目錄的
  暫存檔，完整寫完才換成正式檔名（覆蓋時沿用原本的權限）；中途失敗或取消只刪暫存檔，原檔完全不動。
- **定期 OS 偵測的廠商取自當下回應探測的那張網卡**：雙網卡主機的兩個網段在同一個廣播網域時，Linux 會用任何一張網卡回答本機任何
  一個位址的 ARP，SuperMicro 主機的位址有時由它的 HP 擴充網卡回答，於是被寫成「伺服器 · Hewlett Packard」。現在與「探測」頁
  一樣，用 IP 記錄上的 MAC 查 jt-ipam 自己的 OUI 表。
- **nmap 分不出來的猜測不再當成設備**：新版 Linux 核心常被猜成「HP P2000 G3 NAS」，與 Linux 只差 0~1 個百分點，兩台同款機器一台
  判成儲存設備、一台判成伺服器。第一名是設備類、但通用作業系統只差 2 個百分點以內時，改用通用作業系統那筆。開著 8006 埠
  （Proxmox VE 網頁介面）的主機判為虛擬化主機。
- **掃描代理 1.15.1：OS 偵測遇到慢服務整台白跑**。主機開著像 PVE 8006 這種服務時，nmap 的版本偵測（預設強度會一連試幾十種
  探針）跑超過單台時限，nmap 就把那台的結果整筆丟掉，於是永遠沒有設備類型。改用輕量版本偵測，仍逾時就退回只做 OS 指紋。
- 掃描代理自動更新後留下殭屍行程：更新時正在跑的探測（nmap）結束後沒有人收。新程式啟動時記下這些舊的子行程，每輪收掉。

## [0.6.60] - 2026-10-02

### 新增
- **經由掃描代理中繼主控台**（issue #24 階段二，Beta）。後端連不進客戶網路時，SSH、SFTP、RDP、VNC 主控台可以
  由放在客戶端的掃描代理往外撥回來中繼，每個工作階段一條 WebSocket，客戶端不需要開任何入站連線。在子網路（或 IP）
  的主控台出口選擇，必須是該子網路的掃描代理，所以重疊網段會各走各的代理。全部在網頁上設定，兩道開關預設都關：
  系統設定、掃描代理頁的「允許中繼主控台」（同一處設定允許的埠與同時上限）。代理主機不必做任何事，升級後代理自動
  更新就能用；主機擁有者要否決可以在代理主機寫 `JT_IPAM_RELAY=0`。代理只中繼網頁上允許的範圍（被指派的子網路、
  允許的埠），絕不中繼到迴路或 link-local，票證單次有效並綁定代理，每條中繼都有稽核（含雙向位元組數）。任何失敗
  都會明確拒絕，絕不改用直連。掃描代理 1.15.0；升級時會補上 nginx 設定。
- IP 詳細資料的**各來源最後出現**獨立成一區：來源、時間、距今三欄對齊，最新的那一列標示出來，一眼比較哪個來源還看得到它
  （以前散在基本資料的欄位之間）。LibreNMS 與 Wazuh 的時間可以點，直接帶到裝置頁並捲到該系統的卡片（OCS 原本就可以）。
- **虛實標出客體種類**：Proxmox VE 分得出 KVM 虛擬機與 LXC 容器，VMware 標 VMware（IP 詳細資料與裝置頁）。API 的
  `virt_vm` 多了 `kind`（`vm`／`ct`）。
- 左側選單「進階」底下多了「MAC 位址」，直接進 MAC 歷程頁。

### 修正
- IP 編輯視窗從來沒有存到 IP 層級的跳板覆寫（更新時沒有送這一欄）。
- 代理的即時工作可能遺失：代理重新連線時，伺服器仍保留舊的長輪詢，替已經不在的連線領走工作（代理重啟後的
  第一次主控台中繼因此乾等 15 秒）。
- **停用的跳板不再退回直連**（issue #24）：在重疊網段，直連會連到後端自己網路上的同一個位址，也就是連錯主機，
  而且畫面上看不出來。現在主控台會拒絕並說明「跳板已停用」；要直連請移除跳板指派。
- 排程的 LibreNMS 同步在背景作業頁的摘要一直是空的（只有手動同步有），排程那幾輪「依 ARP 建立 IP」的筆數與沒建的原因
  因此看不到。
- **Proxmox LXC 容器（裡面是 Linux）被判成「儲存設備 · HP」**：nmap 的 OS 指紋把 Linux 的網路堆疊認成某款 HP 儲存設備，
  而設備類型與廠牌照抄了指紋。現在 Recog 以高信心判出不同的 OS 時，指紋的類型與廠牌一併不採用（改依 OS 判成伺服器）；
  虛擬化整合對應得到的虛擬機與容器也不採用指紋的類型與廠牌（沒有特定角色的服務就是一般主機），定期 OS 偵測、手動探測、
  探測完成通知三處判讀一致；類型改了之後舊型號不再沿用。已經判錯的 IP 在下一次 OS 偵測後自動更正。
- 儀表板的「機櫃」卡標題列只留標題與數量；顯示哪個機房與「設定」按鈕移到內文最上方（比照 AI 巡檢卡）。
- 子網路頁「位址範圍（集區） (1)」兩組括號：數量改成標題旁的標籤，IP 清單同。
- MAC 歷程頁下方三張卡片黏在一起，沒有間隔。

## [0.6.59] - 2026-10-01

**安全公告**（2026-11-05 發布）：[GHSA-vp8w-xfgq-69rh](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-vp8w-xfgq-69rh)、[GHSA-px84-gq6c-8w22](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-px84-gq6c-8w22)

CodeQL 判讀後的資安修正：出站請求可以用 IPv4 對映的 IPv6 位址打到伺服器自己、位址檢查改在連線當下（沒有
DNS rebinding 的空窗）、轉址不再把整合權杖帶到別的主機、一般帳號看到的 AI 錯誤改成代碼。LibreNMS 可以依 ARP 表
自動建立 IP（預設關閉；要交換器 MAC 表最近也看過，避免 ARP 快取很久才清造成的殘留）；「未授權 IP」不再對大型 ARP
表抽樣；沒有 LibreNMS 的站台，上線／失聯記錄不再標成來源 librenms（#49）。

### 新增
- **依 LibreNMS ARP 表自動建立 IP**（GitHub #48；LibreNMS 整合設定，**預設關閉**）。IPAM 裡沒有、但
  LibreNMS 的 ARP 表看得到的位址，會自動建一筆紀錄（來源「LibreNMS ARP」，IP 清單標示為自動收錄，變更記錄
  有「新增」）。LibreNMS 的 ARP 沒有時間，有些設備的 ARP 快取幾小時到幾天才清，所以預設要交換器 MAC 表
  （LibreNMS 或 MikroTik 的 FDB）24 小時內也看過這個 MAC，早已離開的設備不會被建回來。只建在唯一的既有
  子網路（重疊網段要設定限定子網路範圍）；代理 ARP、廣播與群播 MAC、網路與廣播位址、一個 IP 多個 MAC、
  冷卻期內的位址，以及（預設）DHCP 動態範圍都會略過；一輪最多 500 筆。背景作業摘要會寫建了幾筆、其餘沒建
  的主要原因。打開之後這些設備不再出現在「未授權 IP」，設定頁有講清楚。

### 修正
- **沒有 LibreNMS 的站台，IP 變更記錄的上線／失聯事件來源顯示 librenms**（GitHub #49）。上線狀態重算從 9 月
  起每個站台都跑，寫異動記錄時卻還寫死來源。現在失聯記為 `system`（證據過期），上線記為讓它上線的那個來源
  （例如 `scanner`、`opnsense`）。該頁的來源篩選也列出所有整合，不再只有七個。沒有 LibreNMS 整合的站台，既有的這類記錄改標為 `system`（有 LibreNMS 的站台分不出來，不動）。
- **大站台的「未授權 IP」大多看不到**：偵測只任取 2,000 個 ARP 位址，清單再照字串排序切成 200 筆，而且不會
  告知。現在與 IPAM 的差集在資料庫算，清單最多列 1,000 筆（最近看到的在前），頁籤會寫出總共有幾筆。
- 儀表板機櫃卡片的設定有時重新整理後就不見：存檔會同時送出兩個偏好設定更新，舊的那個晚到就蓋掉新的。偏好設定改成
  依序送出、一律送最新狀態。
- 手機上裝置清單的名稱會被擠成好幾行（名稱欄沒有寬度）。
- 修改 LibreNMS 整合設定的稽核會記下改了哪些欄位，不再只有「是否更換 token」。
- 後端測試不再把上傳檔寫到 `/var/lib/jt-ipam`（GitHub CI 沒有權限建立，v0.6.58 的 CI 因此紅）。

### 安全性
- **出站請求可以用 IPv4 對映的 IPv6 位址打到伺服器自己**（CodeQL 判讀）。`http://[::ffff:127.0.0.1]/`、
  `[::ffff:169.254.169.254]` 對防護來說既不是本機也不是 link-local，Linux 卻會連到 127.0.0.1；任何登入帳號都能
  用工具頁的 HTTP 檢查打本機服務與雲端中繼資料。現在對映位址一律當成它代表的 IPv4 判斷，並擋下 AWS 的 IPv6
  中繼資料位址 `fd00:ec2::254`。
- **防護改在連線當下套用**。以前檢查時解析一次、HTTP 用戶端連線時再解析一次，兩次之間 DNS 換答案（DNS
  rebinding）就繞過去了。現在所有出站用戶端（各整合、通知、AI、工具頁）在同一步解析、檢查、連到檢查過的位址；
  網址、Host 標頭、SNI 與憑證檢查仍用原本的名稱。
- **轉址不再把認證帶到別的主機**：各整合的權杖（LibreNMS、Proxmox、LLM 金鑰）以前會照樣送給 302 指向的地方。
  同一台主機的轉址與 http 升級 https 仍保留；303（以及 POST 遇到 301／302）改成不帶內容的 GET；查詢參數不再
  每一跳疊一次。
- 工具頁的 TCP、UDP、TLS 檢查比照 HTTP 檢查，拒絕本機、link-local、多播目標（以前可以拿來掃伺服器自己的
  本機埠）；私網照常可以診斷。
- AI 對話、語意搜尋、IP 調查不再把錯誤原文給一般帳號看（內部 LLM 主機名稱、出站防護規則、上游 401 回應）：
  改給可翻譯的錯誤代碼，管理員仍看得到原因。AI 工具執行失敗時，一般帳號只看到例外類別；管理員看得到第一行，但資料庫錯誤附在後面的 SQL 與參數不會出現。
- 解析代理回報的 nmap 結果有兩條正規表示式是二次方（特製輸入要十秒以上、卡住工作程序），已改成線性，結果相同。
- RIPE／TWNIC 匯入（`/import/ripe/commit`）不再回傳帶 SQL 與參數的資料庫錯誤原文，一列失敗也不再讓整批 500。
- 掃描代理 1.14.1：任何一個 DHCP 回覆帶著截斷的選項，以前會中止整個非法 DHCP 偵測視窗，一個壞封包就能
  藏住非法伺服器。

## [0.6.58] - 2026-10-01

MAC 歷程：以一個 MAC 為中心查它用過的 IP、交換器埠與時間軸；異常偵測每一頁都有上線燈並保留上次的結果；
FortiGate、Palo Alto、MikroTik 的站對站 VPN 畫上拓樸圖；MikroTik 第二階段（介面、鄰居、FDB）；
定期 OS 偵測接上 Recog 判讀設備類型；儀表板的機櫃卡片；系統匯入改成串流（記憶體從 1.36 GB 降到 211 MB）；
官網整合架構圖改版。

### 新增
- **儀表板的「機櫃」卡片**（最下面）：直接看機櫃圖，可設定看哪個機房的全部機櫃，或挑幾個機櫃；設定跟著帳號
  （換瀏覽器也一樣）。一次最多畫 12 個，其餘連到機櫃頁。
- **MAC 歷程**（全域搜尋輸入完整 MAC，或點 IP 詳細資料、異動記錄、異常偵測裡的 MAC；工具 → MAC 也有入口）：以一個
  MAC 為中心，列出它用過的 IP（首次與最後出現、目前是否還用著、依據、上線燈）、何時拿到或離開哪個 IP、被哪個 MAC 取代、
  出現在哪台交換器的哪個埠與 VLAN、DHCP 固定分配、是哪台裝置或虛擬機的網卡。隨機（私人）MAC 會標出來並說明限制：
  同一個 IP、主機名稱沒變、換成另一個 MAC 且其中有隨機位址時，列為「可能是同一台」（只是線索，不合併）。依使用者的
  可見範圍縮放；AI 對話與 MCP 有同名工具（`mac_history`）。API：`GET /api/v1/macs/{mac}/history`，MAC 任何寫法都可以。
  查詢走新的運算式索引（migration 0172），5 萬筆異動記錄裡查一個 MAC 約 0.2 ms。
- **定期 OS 偵測判讀設備類型（接上 Recog）。** 掃描代理 1.14.0 起，定期 OS 偵測送回 nmap 的結構化結果（服務、banner、
  網頁標題、伺服器標頭、憑證），而不是一行文字。伺服器用 IP 探測同一套判讀（含 Recog 指紋庫）推出 OS、**設備類型**
  （攝影機、印表機、儲存設備、路由器、交換器、防火牆、無線 AP、VoIP…）與廠牌型號，存進 IP（migration 0169）。對 nginx
  容器實測：代理自己推的是「Linux 4.15 - 5.19, OpenWrt 21.02, MikroTik RouterOS 7.2 - 7.5」，判讀後是 Linux、伺服器、
  nginx 1.30.5。舊版代理照常運作。
- **異常偵測：類型或 OS 突變。** 判讀出的設備類型或 OS 家族從一個確定的值變成另一個時（印表機變成 Windows 主機），
  寫進 IP 異動記錄並列為異常：可能是 IP 被別台機器拿去用，或設備被換掉。從不知道到知道不算、判讀來回搖擺的不列，
  也可以逐 IP 忽略。AI 對話與 MCP 查得到，順便補上三類 AI 以前查不到的（只有 ARP 證據、裝置連結過時、IP 頻繁更換 MAC）。
- IP 清單多了**設備類型**欄（圖示＋類型，滑過去看型號），IP 詳細資料顯示類型與型號；拓樸圖裡類型不明的裝置，
  參考主要 IP 判讀出的類型。
- **MikroTik：介面、鄰居、FDB（第二階段）。** 路由器現在對應到一台 jt-ipam 裝置：在設定裡選，沒選就用 API 位址
  對到的 IP 所屬裝置（migration 0170）。實體介面寫成那台裝置的連接埠（含 MAC 與註解；消失的埠會刪，已接線與手動建立
  的保留）；`/ip/neighbor` 的 LLDP/CDP/MNDP 鄰居有自己的頁籤，並成為拓樸圖上兩台裝置之間的連線；bridge host 表
  （FDB，預設關，可能上萬列）用在拓樸，並以與 LibreNMS 相同的規則填出每個 IP 的交換器位置，只有 MikroTik 沒有
  LibreNMS 的站台也有了。MAC 追蹤、「這個 IP 接在哪個埠」、VLAN 成員與 LibreNMS 的 FDB 清單都認得 MikroTik 交換器。
  對不到裝置時這三段略過，清單顯示「待指定裝置」，不算同步失敗。刪除路由器時 FDB 與鄰居跟著刪，它建的連接埠
  也收回（已接線的保留）。
- **異常偵測每一頁的 IP 都有上線燈。** 未授權 IP、IP 衝突、失聯 IP、對外曝險、非法 DHCP 伺服器、失效 DNS 記錄、
  頻繁換 MAC…有 IP 的列都多一欄「上線狀態」，與 IP 清單同一顆燈、同一套規則（可排序、匯出）；MAC 變動那類一列
  有好幾個 IP，每個 IP 前面各一顆。狀態是**打開頁面當下**算的，不是偵測當時的快照。IPAM 沒有記錄的位址（未授權 IP）
  依各來源的 ARP 觀測判定。未授權 IP 另外帶出 ARP 看到的 MAC（廠商、隨機 MAC、誰看到的、最後時間）與最後出現時間。
  以前只有一個位址，看不出是誰。
- **異常偵測保留上一次的結果。** 手動與排程的結果都存下來，進頁面直接顯示（標出是排程跑的），不用每次重按；頁籤與
  篩選寫進網址，從「探測」按返回會回到同一個頁籤（以前結果被清空、還跳回第一個頁籤）。
- **站對站 VPN 畫上拓樸圖：FortiGate、Palo Alto、MikroTik。** 以前只有 OPNsense 的通道會記本機裝置並配對到對端，
  其他廠牌的通道從沒出現在圖上。FortiGate 的 IPsec 通道現在記得是哪台裝置；Palo Alto 新增 IPsec 通道同步（`show vpn flow`，
  整合設定的「站對站 VPN」預設開，migration 0171）；MikroTik 的 WireGuard 記本機裝置與本機公鑰。配對規則各廠牌共用
  （WireGuard 用公鑰、IPsec 用端點位址），跨廠牌也配得到，例如 FortiGate 對 Palo Alto。拓樸圖預設的「只看子網路」
  也會畫 VPN（以前這個模式不抓 VPN，兩台 WireGuard 對接卻沒有線）。

- **思考檢查**（管理 → LLM / AI，對話模型旁）：用 AI 巡檢與判讀同一套「關閉思考」參數，對對話模型（以及另外指定的
  巡檢、判讀模型）各問一句極短的話，逐個模型說明是否仍先思考、伺服器拒收了哪些參數、花了幾秒。回答是空的也算在思考：
  有些閘道（LiteLLM 接 `ollama/` 模型）不把思考內容轉出來。以前伺服器不照做時，唯一的症狀是很慢或答案被切掉。
  實測 Ollama 0.33 直連，以及經過 LiteLLM 1.103（`ollama_chat/`、`ollama/`）：關閉思考 0.3～0.5 秒回答；同一題不送參數時，
  模型先想 225 字把額度用光，或（`ollama/`）思考內容被藏起來、正文是空的。經過 LiteLLM 的 AI 對話關閉思考後，
  從 21.5 秒變成 2.2 秒。

### 變更
- **Recog 指紋庫有自己的頁面**（管理 → Recog 指紋庫，比照 MAC 製造商資料庫）：版本、指紋數、安裝與上次檢查時間、
  每個指紋檔的筆數、立即檢查更新。版本資訊頁只列 Recog 的版本，點名稱連過去。
- 系統匯出的「要包含的資料」改成一項一列：名稱與筆數同一行（筆數靠右），內容說明在下一行。以前三欄格子裡
  名稱一長就把筆數擠到下一行。
- 系統設定的資安區塊改成一列一個設定（左邊名稱與說明、右邊控制項）；以前三欄格子高低不齊。
- **系統匯入不再把整份匯出檔讀進記憶體。** 改成分段讀兩次：第一次驗證密碼與完整性（順便從結尾讀出各表筆數），
  第二次逐批解析、邊讀邊寫。27.5 MB、42.7 萬列的匯出檔，尖峰記憶體從 1.36 GB 降到 211 MB，速度相同、各表結果一致。
  上傳檔直接寫進暫存目錄，不再整份讀進記憶體。解密後的內容不落地，取代模式在檔案驗證通過前不會清空任何資料，
  檔案格式不變。

### 修正
- nginx 自己的限流擋下的請求，現在也回 `Retry-After: 60` 與 JSON 內容，和後端的 `429` 一致（以前兩樣都沒有）。
  全新安裝直接帶上；升級時替既有站台設定補上（缺少時才補、先備份，`nginx -t` 不過就還原）。
- 「調查」視窗不再把隨機 MAC 說成衝突：同一個 IP 上看到 3 個 MAC、其中兩個是手機或筆電連 Wi‑Fi 的私人（隨機）位址時，
  以前會寫「單一主機不會這樣」；現在改說「多半是同一台換了位址」，只有廠商燒錄的 MAC 超過兩個才照舊警示。
- 機櫃頁的 KALLAX 底下不再多一條橫向捲軸：寬度量測會四捨五入，KALLAX 實際 428.28px 量成 428px，外層少了零點幾 px，
  一律顯示捲軸的 Mac 上每個 KALLAX 都多一條捲軸。
- 深色主題下，嵌入式的機櫃圖（機櫃頁的合併檢視、儀表板）不再多一圈卡片外框：全站卡片外框的樣式蓋過了「去外框」。

### 文件
- 官網首頁的整合架構圖改版：舊圖只放得下 8 套，其餘二十幾套擠在下面的標籤雲。改成「資料來源（依類別逐一列出產品）→
  jt-ipam → 提供給其他系統」，手機自動改成上下排；圖說也修正為「資料來源一律唯讀，只有你開啟的 OPNsense 別名推送與
  憑證派送會寫回」。
- 「哪些來源會自己新增 IP 紀錄」重新排版：會自動建立的來源用三欄表，只比對的十五套改成標籤、每套產品分開列。
- 官網各頁的區塊標題本身就是連結（點了會複製帶錨點的網址），不再另外加「#」；卡片裡的小標題不做連結。
- 所有文件拿掉破折號，改用冒號、逗號、分號與括號。

## [0.6.57] - 2026-10-01

「未裝 Agent 的 IP」改由伺服器分頁、AI 對話可以設定不先思考、錯誤回應保留標頭。另外修正讓 v0.6.56 CI 的
相依套件稽核轉紅的弱點公告。

### 變更
- **「未裝 Agent 的 IP」（Wazuh 與 OCS）由伺服器分頁、篩選、排序。** 有 5.3 萬筆缺口的大型站台，以前每次點進頁籤
  都要下載整份清單（27～42 MB），要 8～10 秒，篩選時瀏覽器還會卡住約 2 秒。現在一次只回一頁（約 180 KB），第一次
  載入 1～3 秒，翻頁遠低於一秒。區段、子網路、單位、狀態篩選、新增的關鍵字篩選，以及每一欄的排序都涵蓋全部缺口，
  而不只是畫面上那一頁；篩選選單的選項也由伺服器提供。匯出仍是符合條件的全部。依子網路、區段、單位排序以前其實
  沒有作用。API 不帶 `page` 時照舊回傳整份清單。
- **AI 對話可以關閉思考**（管理 → LLM / AI，「AI 對話允許模型先思考」；預設開啟，與以前相同）。關閉時每一輪對話
  都送出關閉思考的參數（Ollama 的 `think:false`，OpenAI 相容服務與 LiteLLM 等閘道的 `reasoning_effort` 等），
  會思考的模型回答快很多。伺服器拒絕的參數會拿掉並記住，與 AI 判讀相同。

### 修正
- 錯誤回應把例外帶的標頭丟掉了：`401` 現在帶 `WWW-Authenticate: Bearer`，後端的 `429` 帶 `Retry-After`（限流 60 秒、
  登入失敗鎖定 900 秒）。
- 繁中變更記錄漏了 0.6.56 那一段；現在有測試確保兩份變更記錄的最新版本一致。

### 安全性
- 前端相依套件：axios 1.20.0（2026-09-30 公告的弱點）、建置工具裡的 brace-expansion 與 js-yaml（2026-09-29）。
  它們讓 v0.6.56 的 CI 稽核作業轉紅。

### 文件
- API 使用手冊：`/wazuh/missing-agents` 與 `/ocs/missing-agents` 的分頁、篩選、排序參數，以及 `401`/`429` 的標頭。
  發版測試清單涵蓋這些異動。
- **功能地圖重寫**：三種語言都是一項一行，整合逐一列出產品（每一套 DNS 伺服器、Kea、ISC DHCP、OCS Inventory NG、
  AdGuard Home、Palo Alto、MikroTik），並補上漏寫的功能（IP 探測、裝置匯入、掃描代理負載、機櫃圖嵌入、系統匯出 / 匯入、
  AI 設定等）。首頁的整合徽章與「哪些來源會自己新增 IP 紀錄」表也補上同樣的產品，README 補上 Wazuh 與 OCS。
- **文件站每個區塊標題都有 `#` 連結**，錨點固定為英文：不在頂列上的區塊也能分享連結，打開就捲到那一區；點 `#` 也會
  複製連結。API 使用手冊指到節裡的小標題時，會切到那一節並捲過去（以前會退回第 1 節）。
- 文件的斜線一律用半形。

## [0.6.56] - 2026-09-30

超大規模環境第二輪（其他所有整合、非管理員帳號、背景作業、系統匯出/匯入）以及拿 API 使用手冊逐條對照程式時
找到的問題。

### 安全性
- **使用者管理、OPNsense、Wazuh 的稽核記錄從來沒記到是誰做的。** 二十支端點從一個沒有人設定的請求屬性取操作者，
  於是建立/刪除帳號、改群組成員（＝權限）、修改這兩個整合都留下沒有操作者的記錄。現在 JWT 與 API 權杖兩條路
  都會設定已驗證的使用者。
- **AI 工具讀得到 REST API 不給的資料。** 掃描代理、憑證與派送、Wazuh 代理與缺口、OCS 電腦在 REST 是管理員限定，
  在 AI 對話與 MCP 卻開放給有萬用讀取權限的帳號。現在都改成管理員限定，並有測試把每個工具綁到它對應的 REST 端點。
- **透過 MCP `tools/call` 的異動會寫稽核**（`mcp_tool_exec`：工具、摘要、管道、來源 IP）。它與 AI 對話不同，
  不經確認直接執行；手冊已寫明。
- phpIPAM 的 Basic-Auth 登入沒有限流：nginx 的 `/api/phpipam/user/` 從來對不到實際路徑
  `/api/phpipam/<app_id>/user/`。範本已修正，升級時會修補既有站台。
- 相依套件：PyJWT ≥ 2.14（2.13 有 11 個 CVE）、urllib3 ≥ 2.8（2.7 有 3 個 CVE）。

### 修正
- **超過約 6,500 個 IP 的站台，全站上線重算整個失敗。** 它把每個 IP 一列塞進同一個 INSERT，超過資料庫驅動的
  參數上限，於是上線/離線狀態停止更新（每 5 分鐘一次，不出聲）。現在 14.5 萬個 IP 約 10 秒跑完。
- **看得到超過 32,767 個物件的帳號，每個清單頁與 AI 工具都回 500**（可見範圍被當成一個個參數傳）。整個後端改用
  單一陣列參數，守門測試涵蓋所有模組。
- 限定客戶範圍的帳號打開儀表板回 500。
- Wazuh 與 Zabbix：同一個回應裡同一個代理/主機出現兩次，整輪同步失敗。
- DNS 同步在多筆重疊位址中任挑一筆掛名稱；現在只接受唯一的比對。
- 裝置有主要 IP 時，`GET /api/v1/librenms/devices` 回 500。
- **MCP 的 `POST /api/mcp`（不帶斜線）回 405**：那正是手冊與用戶端設定產生器給的網址。兩種寫法現在都可以。
- **nginx 後面的機櫃嵌入 SVG 無法從別的網站嵌入**：全站的 `Cross-Origin-Resource-Policy: same-origin` 擋住了
  `<img>`，圖片規則還讓它快取 30 天。
- nginx 後面的 `/readyz` 回的是網頁（永遠 200）；現在會打到後端（資料庫＋Redis）。
- MAC 漂移在任何多台交換器的網路都是誤報（一台主機在每一條上行埠也都看得到）。現在改成「同一台交換器上換了埠」，
  顯示從哪個埠換到哪個埠與時間；VM 遷移、隨機 MAC、在共用埠之間移動另列為參考，不發通知。
- 拓樸圖從來沒有用 ARP 畫出裝置到子網路的連線（拿 LibreNMS 的裝置編號去比 jt-ipam 的編號）；AI 的 `trace_mac`
  工具也是同樣的錯，對非管理員從來沒顯示過交換器埠。
- 經過 LiteLLM 這類 LLM 閘道時：伺服器拒絕其中一個「不要思考」參數，三個會一起拿掉（包括 LiteLLM 會轉成 Ollama
  `think:false` 的 `reasoning_effort`），結果思考從來沒被關掉。現在只拿掉被拒絕的那個，並依伺服器與模型記住。

### 變更
- **整合不再逐筆查詢。** 3 萬個代理的 Wazuh 同步 334 秒 → 16 秒；SCA 每輪最多更新 200 個代理、最久沒查的先查，
  遇到 HTTP 429 就停（migration 0168）。五家防火牆共用一個整批寫入 ARP/DHCP 租約/VPN 連線的元件（Windows DHCP、
  Kea、ISC DHCP 也用它）；OCS、Zabbix、ESXi、DNS、AdGuard、Proxmox 先一次載入需要的資料。
- **系統匯出改為串流**（14.5 萬個 IP 的記憶體用量：預設範圍 1.7 GB → 150 MB、完整範圍 5.4 GB → 350 MB；檔案格式
  不變）。匯入每個敘述寫 1,000 列。稽核鏈分批驗證。
- Wazuh/OCS 頁點進頁籤才抓「未裝 Agent 的 IP」（與 Wazuh 的完整代理清單）：大型站台打開頁面 17 秒 → 1.5 秒。
- **AI 判讀可以指定自己的模型**（管理 → LLM/AI）：未授權 IP 判讀、IP 調查的敘述、防火牆規則異動解讀。留空＝沿用
  對話模型，與以前相同。

### 文件
- **API 使用手冊對照程式重寫**（zh/en/ja 共 21 節）：OCS、ESXi、Kea、ISC DHCP、IP 探測、事件規則、跳板主機、
  AI 巡檢、IP 調查、系統管理、機櫃嵌入原本都沒寫；許多敘述是錯的（`/api/v1/me`、刪除子網路、限流、權限、每頁筆數、
  MCP）。有測試確保每個 API 群組都在手冊裡、手冊裡的每個路徑都真的存在。
- 發版測試清單涵蓋所有近期異動，繁中版清單也補齊了。

## [0.6.55] - 2026-09-30

超大規模環境。GitHub issue #47（一台裝置累積三萬多個埠，LibreNMS 同步整支失敗）顯示程式在很多地方
假設「一次查詢放得下」。於是灌了一個大型站台（2,000 個 /24 加一個滿的 /16、14.5 萬個 IP、2 萬台裝置、
20 萬個埠（其中一台 4 萬個）、29 萬筆 FDB、10 萬筆租約、50 萬筆 IP 異動、100 萬筆逐日上線，
`backend/tests/seed_scale.py`），把每一支 GET、同步流程、異常偵測，以及每一頁（真實瀏覽器）都跑過一遍。

### 修正
- **LibreNMS 同步出現「the number of query arguments cannot exceed 32767」（#47）**：會隨網路規模成長的
  清單（一台裝置的埠、一個網段的 IP、租約、代理…）改成單一陣列參數（`app.core.sqlin.in_values()`），
  涵蓋清理連接埠、連接埠分頁、主機名稱來源、DHCP、上線長條圖、異常偵測、拓樸、Wazuh/OCS「未裝 Agent」
  （大站台也會 500）、OCS、Proxmox、LibreNMS。守門測試擋住這些模組再出現 Python 清單的 `IN`。
- **56 個外鍵欄位沒有索引**（migration 0167）：刪除被參照的列時，每刪一列就把子表掃一遍，清三萬三千個埠
  要 106 秒（現在 8 秒），刪一個 /16 時每個 IP 都把好幾張表掃一遍。新增外鍵沒建索引時守門測試會失敗。
- **打開拓樸圖會讓整個後端卡住**：推骨幹鏈路時把每一對交換器都拿來比對全部的埠（5,000 台交換器：單核滿載
  十幾分鐘、所有請求都卡著）。改成只看真的互相看得到的那幾對（在 200 組隨機拓樸上驗證與舊寫法結果完全
  相同）。纜線端點也改成一次查完（2 萬台裝置 53 秒 → 20 秒）。超過 2,000 台時不建圖，畫面（與 AI 工具）
  請使用者先用子網路篩選。
- **5,000 台裝置的 LibreNMS 同步從約 14.5 分鐘降到約 1.5 分鐘**：ARP 563 秒 → 22 秒（29 萬次查詢 → 6 次）、
  連接埠 202 秒 → 1 秒、裝置 31 秒 → 15 秒；沒變的資料不再每輪重寫。裝置的 IP 欄位填的不是 IP（主機名稱）
  時不再讓整輪裝置同步崩掉。
- 主機名稱來源與 DHCP 租約目擊改成整批寫入（一輪十萬個名稱原本就是十萬次查詢）。
- **/16 的子網路頁**：只載入前 1,000 個位址，而且 1,000 列一次畫出來（瀏覽器卡住約 10 秒）。表格改為分頁；
  只列出前 1,000 個時講清楚，並連到可分頁、搜尋的 IP 位址清單；IP 指示計改用後端彙總的每個 /24 已用數
  （滿的 /16 原本只畫出 4 格）。
- OUI 搜尋沒帶條件時回 500，改為 400。

## [0.6.54] - 2026-09-29

**安全公告**（2026-11-05 發布）：[GHSA-p979-6ff6-rf28](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-p979-6ff6-rf28)

### 新增
- **IP 探測加入 Recog 指紋庫（選用）**：探測會把主機自己回的文字（SSH banner、HTTP `Server` 標頭、網頁標題、
  TLS 憑證的 Subject/Issuer、SMB 回報的 OS、FTP/SMTP/POP3/IMAP/telnet banner）拿去比對
  [Recog](https://github.com/rapid7/recog)（Rapid7，BSD-2-Clause）。認得出 nmap 認不出的東西：廠商的出廠預設憑證
  （FortiGate、Synology）、管理介面的標題、OpenSSH 註解裡的發行版（「Ubuntu Linux 20.04」而不是「Linux 4.15 - 5.8」）。
  結果補上設備類型、OS、硬體廠牌、**型號**，以及 nmap 沒認出產品的埠上跑的軟體，每一項都列在判斷依據（`recog:…`）；
  遵守 Recog 自己標明「不下結論」的條目（例如 Let's Encrypt、Samba 偽裝的「Windows 6.1」），廠商預設憑證上的名稱
  也不再被當成這台的名稱。
  Recog 的 Ruby 正規式轉成 Python 後，每條指紋都要通過自己附的範例才收，否則剔除（3.2.0 保留 4,671/4,676 條）；
  可能被惡意 banner 拖成指數時間的寫法直接拒收，比對的輸入也限制長度。下載檔比對 GitHub 公布的 SHA-256，
  只讀 `xml/*.xml`、有大小上限、走 defusedxml。存在資料庫（migration 0166，一個指紋檔一列）。
  `jt-ipam.sh install`/`upgrade` 會下載（失敗只警告，探測照常能用；離線主機用 `--recog-zip <檔案>`），
  之後 **jt-ipam-recog-refresh.timer 每週檢查一次 GitHub**（Recog 約每 1～6 週發佈一版）。「版本資訊」顯示已安裝的
  版本、指紋數、上次檢查時間與「立即檢查更新」按鈕；系統診斷在沒安裝、或三週沒更新成功時提出警告。
  CLI：`python -m app.cli.recog update [--force] [--file …]`/`status`。
- 掃描代理 1.13.0：回報憑證 Subject/Issuer 的完整欄位（文字輸出沒有 OU、L，而設備預設憑證正是靠這些認的），
  以及主機層腳本的結果（`smb-os-discovery` 一直都有執行，輸出卻被丟掉）。

### 修正
- **OUI 與 GeoIP 的排程更新從來沒被安裝過**：客戶站台的 MAC 廠商與 GeoIP 從不自動更新；有這個 unit 的主機，
  OUI 那支指向一個從沒進版控的腳本（每個月都失敗）。安裝與升級現在會裝好三個排程（GeoIP、OUI、Recog），
  新主機會立刻抓一次 OUI 清單，`doctor` 會檢查，`uninstall` 會移除。
- 設了回應大小上限的對外請求會把 gzip 解兩次（每一次打 GitHub API 都解壓失敗），也不會跟轉址。兩者都已修正；
  上限仍以解壓後的大小計算。
- 資安（CodeQL）：「工具 → HTTP 檢查」可以讓伺服器去抓迴路與 link-local 位址（雲端 metadata），現在每一跳
  （含轉址）都會檢查；登入頁的 `?next=` 接受 `//host` 與 `/\host`，登入後可能被帶到別的網站，現在只跟同源路徑。
  另有強化：改用線性時間的檢查取代會回溯的正規式、系統轉移與平面圖檔案的路徑限制、部分錯誤訊息少帶細節。

### 變更
- IP 探測：完全沒有回應的主機摘要寫「沒有回應」（代理 1.12.1 會算關閉的埠）；類型、OS、廠牌標明是推測；
  判斷看整台主機（開了影音串流的 NAS 不再被當成攝影機，Samba 不再被當成 Windows）；以位址探測時顯示 ARP 最後
  看到的時間；連接埠表的欄寬依內容。

## [0.6.53] - 2026-09-29

### 新增
- **裝置匯入（#46）**：裝置清單原本只能匯出。匯入接受 CSV 或 Excel（.xlsx），欄位看檔頭，連清單自己匯出的檔頭
  （任何介面語言）都認得，類型寫代碼或顯示文字都可以。地點、機櫃、單位寫名稱（只寫機櫃時地點由機櫃推出來；
  兩個地點都有同名機櫃時要一併寫地點）；IP 只對應 IPAM 裡已有的位址，也不會把別台裝置的 IP 搶過來。已存在的裝置
  （名稱相同）可以略過或更新，空白欄位不變更。每一列都先預覽（新增/更新/略過/錯誤與原因），驗證跟 API 同一套，
  包括同一個檔案裡的機櫃位置重疊；有錯的列不會寫入。實際匯入走背景作業，每台裝置都寫稽核。範本可以下載空白的，
  或帶出全部現有裝置，改完用「更新」模式匯回來。
- **獨立的 Kea DHCP Server（#45）**：經 Kea 的 JSON 控制 API 讀發放範圍、保留與租約，經控制代理（Kea 2.x）或直接連
  DHCP 伺服器自己的 HTTP 控制通道（Kea 3.0），兩種會自動判斷。有載入 host_cmds 時也讀資料庫裡的保留；沒有 lease_cmds 時
  範圍與保留照樣同步，頁面會提示租約需要 lease_cmds。選用 HTTP 基本認證（密碼加密存放）。已對真的 Kea 2.4.1 與 3.0.4 實測。
  Migration 0165。
- **獨立的 ISC DHCP Server（isc-dhcp-server，#45）**：它沒有能列出租約的 API，所以由裝在 DHCP 主機上的掃描代理（代理 1.12.0，
  會自動更新）在本機讀 dhcpd.conf（含 include 的檔案）與 dhcpd.leases，只回報解析後的範圍、固定分配與有效租約，不送檔案原文
  （dhcpd.conf 裡常有 DDNS/OMAPI 金鑰）。路徑只能在 DHCP 主機上設定（`JT_IPAM_DHCPD_CONF`/`JT_IPAM_DHCPD_LEASES`），
  伺服器端改不了。讀不到檔時保留原本的資料、講清楚是哪個檔與原因；代理不再回報時來源會被標成失敗。已對真的 isc-dhcpd
  4.4.3-P1 實測。兩種主機在非法 DHCP 偵測裡都算已知的 DHCP 伺服器（Windows DHCP 主機也補上了）。
- **異常偵測清單也能「探測」（只有管理員）**：每一列是單一主機的類別（IP 衝突、失聯 IP、未授權 IP、非法 DHCP 伺服器、
  對外曝險、重複的 IP 紀錄、僅 ARP 看得到、裝置關聯可能過期、IP 頻繁更換 MAC），操作欄多了「探測」，開的是跟 IP 詳細頁
  同一個探測頁。IPAM 沒有記錄的位址（未授權 IP）以位址探測：位址必須落在 IPAM 管理的子網路內、由那個子網路的掃描代理執行；
  不在任何管理網段的位址、網路位址/廣播位址，以及由不同代理負責的重疊網段一律拒絕。頁面上會標出「IPAM 沒有記錄」。
- **所有表格的欄寬都可以拖拉標頭右緣調整**：做在表格元件這一層，現有與之後新增的清單都會有；少數手寫、有欄位標頭的表格
  （VLAN 成員、IP 的防火牆規則、代理相依套件、通知矩陣）改用 `v-col-resize`。拖拉之前的排版與原本相同。
- **頁籤列放不下時，兩端有左右捲動按鈕**（按兩下直接到底），沒有滾輪的滑鼠也到得了最左、最右的頁籤。

### 變更
- **異常偵測的表格依內容決定短欄寬度**（狀況、來源、介面、埠…），最後一欄拿到剩下的寬度，放不下就換行、不再截斷。
  操作（探測、忽略這個 IP、AI 判讀）併成一欄；視窗窄時按鈕只剩圖示，滑過會顯示是哪一顆。
- **防火牆規則劣化**多了「防火牆」欄（同名規則可能來自好幾台），「狀況」改顯示文字而不是代碼。

### 修正
- **裝置匯出的地點、機櫃、單位是內部編號**：改成匯出名稱（類型與虛實也改成文字）。
- **LibreNMS 同步 FDB 撞 `fdb_entry_unique`、作業卡在「執行中」（#43）**：同一次回應裡同一組 MAC/埠/VLAN 可能出現兩次，
  改成在記憶體裡合併。作業裡的資料庫連線壞掉時，作業一定會結束成「失敗」並帶錯誤，不會停在「執行中」。
- **整合連不上卻回報「成功、0 筆」（#44）**：Proxmox 所有節點都失敗、LibreNMS/AdGuard 連不上或認證失敗時，作業改為失敗並帶最後一個錯誤。
- **Windows DHCP 與 Kea 的「測試連線」在主機沒回應時，顯示的是瀏覽器自己的 15 秒逾時**，看不到真正的原因。
- **防火牆規則劣化的誤報**：OPNsense 自動產生的 Anti-Lockout 規則被當成「埠轉發的目標位址不在 IPAM」；目標是別名的埠轉發
  也被這樣報；WAN 上一條只放行 ICMP（ping）的規則被報成「any → any，等於這個介面沒有防火牆」。any → any 現在指的是
  任何協定、任何埠都放行。

## [0.6.52] - 2026-09-28

### 新增
- **IP 探測（只有管理員）**：IP 的「調查」左邊多了「探測」，會開一個頁面，由負責這個子網路的掃描代理識別這個位址：
  開放的服務與版本、作業系統指紋、TLS 憑證與網頁標題，以及名稱查詢（反解、NetBIOS、mDNS）。只讀取資訊、不會嘗試登入，
  腳本清單寫死在代理裡。頁面上看得到目前在哪個階段、歷次結果都保留、每次都跟上一次比對（新開/關閉/版本變更）、
  原始結果可以下載成 JSON，並列出應用程式（包括只能從自簽憑證認出來的軟體）。關掉頁面不會中斷。
  探測也會出現在「作業」頁，完成或失敗時通知發起的人（通知矩陣 `identify.done`）。同一個 IP 同時只能有一個探測，
  每次發起都寫稽核。Migration 0162。
- **掃描代理負載**：每一輪都自動記錄（保留 7 天）。掃描代理頁多了「負載」欄（上線偵測一輪耗時 ÷ 週期、背景待辦），
  點下去是負載面板：耗時趨勢、逐子網路耗時，以及可以直接照做的建議（移哪幾個子網路、哪個子網路特別慢、哪個太大），
  也能在面板上把子網路移到別的代理。連續 3 輪過重才通知管理員、只發一次，恢復時再發一次（`agent.overloaded`）。
  不會自動搬子網路：代理要跟網段在同一層才拿得到 MAC 與 NetBIOS 名稱。Migration 0163–0164。
- **每一個畫面都用手機寬度檢查過**：`e2e/mobile-all-routes.spec.ts` 以 390px 打開每一條路由，整頁可左右捲、
  內容被裁掉或跑出畫面、文字被擠成一字一行都會失敗。

### 變更
- **掃描代理的上線偵測立刻回報**（代理 1.11.0，會自動更新）：ping/TCP/ARP/DHCP 每個子網路做完就回報；
  反解、NetBIOS、mDNS、OS 指紋改在背景限量平行執行，名稱查詢不等 nmap。以前有 OS 指紋的那一輪可能跑超過一小時，
  這段期間所有子網路的上線狀態都沒有更新。背景結果只補資料，不算上線證據、不會自動新增 IP，伺服器重啟時會重送。
- **大子網路分段輪替掃描**：單輪上限從 1024 提高到 4096 個位址，更大的子網路每輪掃下一段、輪流掃完，
  不再永遠只掃前段。掃完一整遍的時間超過上線判定門檻時算過重，並建議切小子網路。

### 修正
- **高解析度螢幕上的 guacd 主控台**：遠端畫面改用裝置像素計算（與官方用戶端相同），SSH 主控台在 Retina 螢幕上的字不再大一倍。
- **SSH 主控台在 guacd 引擎下可以調字級**：A−/A+ 在連線中直接生效（只放行字級這一個參數給 guacd，並驗證數值），字級會記住。
- **手機版面**：側欄用手指滑得動、不會捲到後面的頁面；主控台狀態列會換行；通知框不超出畫面；機櫃圖預設比例依畫面縮小；
  分頁列換行；欄位被擠成一字一行的表格改成可左右捲；phpIPAM 遷移步驟、系統匯出卡片、Graylog 說明與通知矩陣都放得進畫面。
- **AI 巡檢的用語**：用語替換不再跨詞誤轉，「生產環境」改用台灣用語「正式環境」，發現裡的欄位原名依閱讀者的語言
  加註畫面上的名稱（例如「狀態（state）為使用中（active）」）。
- 子網路的 IP 清單「只看失聯」「只看 DHCP」與篩選字會疊加；「符合 N 個」是實際列出的筆數。
- 大量刪除 IP 與單筆刪除一樣會開始冷卻期，並記進 IP 異動記錄。
- OCS 卡片：記憶體如實顯示安裝量與可用量；Ceph RBD、ZFS zvol、DRBD 不再列成實體磁碟。
- 探測不再把開了 CUPS 的 Linux 主機判成印表機；憑證上的名稱要長得像主機名稱才算名稱。
- 繁中文字不再用「實例」指一個整合。

## [0.6.51] - 2026-09-27

### 新增
- **裝置明細的 OCS 卡片顯示 OCS 自己回報的硬體**：製造商/型號/序號改取 OCS 的資料，不再讀裝置欄位
  （裝置欄位可能是別的來源填的：LibreNMS 建立的 Windows 電腦顯示成「windows/Intel x64」，其實是 OS 與 CPU 架構）。
  新增機殼類型、主機板、BIOS，以及主要零件：處理器（核心/執行緒）、記憶體（總量與模組）、實體磁碟（不含 zram/loop）、
  顯示卡（同一張卡被 lspci 與驅動各報一次時合併；lspci 的 BAR 大小不當成顯示記憶體）。
  系統序號是出廠佔位（「0123456789」）時改顯示主機板序號並標出來。存在 `ip_addresses.ocs_hw`（migration 0160），
  下一次 OCS 同步後填上；在那之前卡片會說明。
- **「未裝 Agent 的 IP」可依上線狀態篩選**（Wazuh、OCS 兩頁）：新增狀態欄（與 IP 清單同一顆燈號）與狀態篩選，判斷規則相同。
- **連接埠/佈線的 MAC 欄顯示廠商**：MAC 下方一行，與 IP 清單相同。

### 修正
- **裝置連接埠跟著 LibreNMS 走**：拔掉的網卡、USB 網卡，LibreNMS 已標成刪除，裝置的連接埠還列著。同步以前只新增、從不刪。
  匯入的埠現在記下來源（migration 0161），完整讀取後 LibreNMS 不再回報的埠清掉；自己建的、已接線、有穿透對應的埠不動；
  讀取失敗或讀到 0 個埠時不刪。「從來源匯入」同一套規則，並講出清掉幾個。
- Docker/Podman 容器的 `veth…` 介面不再匯入成裝置連接埠（實機一台累積 41 個）；沒自訂過偽介面樣式的站台升級時自動補上。
- 裝置欄位裡「不是硬體資訊」的值（OS 名稱當廠牌、CPU 架構當型號）在 OCS 有真值時換掉；使用者填的值不動。
  裝置上的出廠佔位序號改用主機板序號。
- 「未裝 Agent 的 IP」匯出的子網路、區段、單位一直是空白（欄位 key 與資料欄位名不同），已修；表格匯出可逐欄自帶匯出值。
- AI 對話的 IP 詳細工具帶上 OCS 硬體摘要。

## [0.6.50] - 2026-09-27

### 修正
- **版本資訊的「必要相依」卡片不再把名稱欄擠成一行一個字**。guacd 回報的版本字串很長
  （例如 `…（build 3）for Ubuntu 24.04 LTS (amd64)`），放在卡片右邊又不能換行，就把名稱欄壓扁了。
  現在右邊只顯示狀態；版本去掉 OS 後綴，另起一行放在名稱下方；名稱欄保留最小寬度（桌面與手機寬度都驗過）。
- **確認框、下拉選單、對話框不再被 AI 助手浮動按鈕蓋住**。浮動按鈕原本疊在所有彈出層上面（z-index 9000，Naive UI 的彈出層從 2000 起跳）：
  開在畫面右下角的刪除確認框，「確定」有一半壓在按鈕底下，點下去開的是 AI 助手、東西沒刪掉（這版發佈前的位址範圍 e2e 抓到）。
  現在浮動按鈕仍在頁面內容之上，但在彈出層與手機側欄底下。

### 文件
- **明確列出支援的發行版本**：Debian 12/13、Ubuntu 22.04/24.04/26.04，限 x86_64。
  guacd 從 0.6.49 起是必要元件，而且只替這幾個版本預編，原本寫的「Debian 12 以上/Ubuntu 22.04 以上」已經不對。
  INSTALL（中、英、日）新增「支援的發行版本」一節：為什麼是這些版本、衍生版/其他版本/ARM 會怎樣、
  OS 出新版時怎麼加入，以及其他 Debian/Ubuntu 版本可以走 `--guacd-tarball`。README 與官網也改成同一份清單。

### 測試
- SFTP 路徑實測的票證測試改用假的 Redis（與其他票證測試一致），不再需要真的 Redis（CI 沒有 Redis，所以會失敗）。

## [0.6.49] - 2026-09-27

### 變更
- **RDP 與 VNC 主控台預設改用 guacd，guacd 改為必要元件**（GitHub issue #42）；舊引擎 aardwolf 改為選用的備用引擎
  （它的預編套件只到 Python 3.13，在 3.14 上會當掉）。已安裝的站台升級時一併改成 guacd（migration 0158；SSH 不動）。
  安裝時一定會裝 guacd，裝不起來就停下來並講怎麼補（`--guacd-tarball`）；升級時沒裝就裝上，裝不起來會大聲警告但照樣完成升級。
- guacd 停掉時，RDP/VNC 暫時退回可用的內建引擎，不會整個連不上；`doctor` 與「系統診斷」列為失敗並附修法。
  引擎在發票證時決定並寫進票證，連線途中 guacd 起落不會讓瀏覽器與伺服器講不同的協定。
- 「版本資訊」新增「必要相依」：列出 guacd（版本、是否在執行）；aardwolf 移到「選用相依」，沒裝不再警告。
- 系統設定：RDP/VNC 標示「guacd（預設）」、SSH 標示「內建（預設）」；guacd 狀態載入前不再先閃一個紅色的「連不到」。

### 新增
- **偵測到的 DHCP 發放範圍自動加進子網路的「位址範圍（集區）」**：標「自動」與來源（例如 firewall-a · KEA），跟著上游同步
  （改了就換、不再回報或整合刪除就移除）；手動建立的範圍一律不動；落點不唯一（重疊網段）或跟既有範圍重疊時不建（migration 0159）。
  自動建立的範圍不能手動改或刪（要改請改 DHCP 伺服器），也不會在 DHCP 使用率裡重複計算。
- **SFTP 單檔上下傳上限可以在系統設定改**（預設維持 100 MB，最大 100 GB）。改了上限會由瀏覽器**自動實測傳輸路徑**
  （瀏覽器 → 前端反向代理 → IPAM 的 nginx → 後端，走跟 SFTP 同一條 WebSocket 路徑），講出上下傳速度與傳一個上限大小的檔案要多久；
  路上有一層吃不下時講出是哪一種（WebSocket 不通、1009 訊息太大、傳到一半被切、資料送不過去）。上限放大過的話，每次打開設定頁都會再測一次。
- **SFTP 大檔下載直接寫入磁碟**：超過 64 MB 在 Chrome/Edge 會先問存到哪裡、邊收邊寫，不再整個收進記憶體；其他瀏覽器 2 GB 以上會講明
  要換瀏覽器或用 scp；下載中顯示進度；超過上限當場提示。
- **手機版側欄**：窄螢幕時側欄整個收起、內容用滿畫面寬；左上角按鈕叫出來、疊在內容上；點選功能、點旁邊暗掉的地方或按 Esc 就收回。
- **刪除整合時一併收回它的資料**：刪掉 DNS、防火牆、DHCP、LibreNMS、Zabbix、Wazuh、OCS、Proxmox、ESXi、掃描代理時，
  它回報的主機名稱、租約/固定分配標記、發放範圍、NAT、VPN 通道、VM 鏡像一併清掉（以前留著，而且再也不會有同步去清）。
- **掃描代理 1.8.1**：反解時 DNS 明確回答「沒有這筆 PTR」才清掉舊名（逾時、DNS 連不上不清）；以前查不到就什麼都不說，舊名永遠留著。
  代理會自動更新。

### 修正
- **上游不再回報的資料終於會清掉**（使用者回報：IP 換了新主機、DNS 記錄已刪、手動同步過，仍頂著舊主機的名字）。稽核全部整合後修正：
  - 主機名稱：16 個來源（DNS、AdGuard、Windows DHCP、五家防火牆、LibreNMS、Proxmox、Zabbix、Wazuh、OCS、掃描代理的反解/NetBIOS/mDNS）
    沒有一個會清。改成每個來源的每一台各自記錄（migration 0155），**只在那台這一輪完整抓取成功時**清掉它不再回報的；讀取失敗、
    部分失敗不清；一次要清掉一大半、或完整讀取卻回 0 筆時由斷路器擋下並寫進錯誤；多台同類整合互不刪除。升級前的舊資料由真實同步認領，
    只有一台的來源立刻生效，多台的等 24 小時沒人認領才清。Proxmox、Zabbix、Wazuh、OCS、掃描代理改名成字典序較大的名字永遠不生效，也已修正。
  - DNS：伺服器上已刪除的記錄同步後刪除；讀取失敗或讀到 0 筆的 zone 不刪；部分失敗的 zone 會留在錯誤訊息裡（以前最後一律清成成功）。
  - 「有 DHCP 租約」標記：以前是六個 DHCP 來源共用一個布林、各清各的（沒設關聯子網路就永遠不清、Palo Alto 從不清、有設範圍時會清掉別的
    來源還發著的租約）。改成逐來源記錄、標記由全部來源推導（migration 0156）；7 天沒再回報的租約不再算數。Windows DHCP 的過期/被拒絕項目
    與沒人使用的保留位址不再算成租約。
  - Proxmox：PVE 上已刪除的 VM/CT 同步後移除；VM 主 IP 每輪重算（以前只設一次，VM 改 IP 或 VMID 被重用時，從舊 IP 開主控台會開到錯的
    guest）。兩台都叫 pve 的獨立節點不再共用同一個叢集；ESXi 整合名稱剛好等於某個 PVE 叢集名時，不再把 PVE 的 VM 當成自己的刪掉。
  - Wazuh：已從 Wazuh 刪除的代理從鏡像移除；主機名稱與 OS 只採用「現在還代表這個 IP」的代理（同一個 IP 有新舊兩個代理時以前任意取一個）。
  - LibreNMS：刪除的裝置同步後移除（連同 VLAN 對應、ARP、FDB）；裝置上拿掉的 VLAN 不再對應；排程同步也套用偽介面過濾（Windows 的
    ethernet_N 以前每輪又加回來）；IP 換了機器時清掉上一台的交換器埠，只是關機的機器保留最後位置。
  - OCS：Linux agent 回報的 BMC（IPMI）網卡不再拿來比對（以前主機的 OS 與名稱被寫到 BMC 的 IP 上）；同一個 MAC 在兩筆 IP 上（例如改固定 IP
    之前的舊 DHCP 位址）時以網卡回報的 IP 分辨；完整同步後沒再對到的 IP、以及過期的盤點，清掉 OCS 的 OS 與盤點編號。
  - VPN 通道歸屬改看來源欄位（migration 0157）：防火牆改名後舊通道不再變成孤兒；MikroTik 最後一個 peer 刪掉後也會清；
    MikroTik 沒握手的 WireGuard peer 以前寫入資料表不允許的狀態值，讓整段 VPN 同步失敗。
- **連不上反而整批刪、還回報成功**：OPNsense（NAT、VPN 通道、發放範圍、固定分配）、FortiGate（政策、NAT、位址物件、發放範圍、固定分配、IPsec；
  VDOM 清單讀不到時也不再當成完整清單）、pfSense（固定分配、額外位址集區）、Palo Alto（vsys 清單讀不到時的 NAT）、Windows DHCP（某個 scope
  讀取失敗時的租約標記與名稱）。改成讀取失敗就保留既有資料並寫進錯誤；OPNsense 的部分失敗也會顯示了。規則異動偵測遇到整份規則變空（讀取出問題）
  時不再存快照、不再發「全部移除」的假告警。
- **重疊網段不再任意挑**：同一個 IP 在好幾個單位的子網路都有、整合又沒設關聯子網路時，主機名稱、MAC、上線證據、租約標記以前會掛到任意一筆
  （常是別的單位）；現在不明確就不寫、也不新建。
- **上線判定每輪同步都重算**：以前只在 LibreNMS 同步時重算，沒有 LibreNMS 的站台 IP 永遠不會變回離線。AdGuard 的時間不再當成上線證據
  （它只代表設定裡有這個 IP，關機的機器也一直亮綠燈），欄位改名「最後出現（AdGuard 設定）」。清單上的紅色「非法 DHCP」標記與異常偵測用同一個
  時間窗（7 天）。防火牆 ARP 觀測時間取較新的（同廠牌兩台防火牆以前會把時間往回改）。
- **MikroTik 的租約主機名稱被寫成「手動」**，蓋過使用者手動填的值、永遠不清：改用自己的來源；未知來源一律拒絕。已被寫錯的少數 IP 可在
  「主機名稱來源」刪掉那筆手動。
- **IP 編輯表單沒改的主機名稱、MAC 被當成手動輸入**：只改說明、按儲存，當時顯示的名稱就被凍結成手動、MAC 來源被標成手動。現在值沒變就不算編輯；
  明確輸入的新名稱若會被其他來源蓋掉，自動固定成用手動（以前存完馬上被蓋回去、沒有任何提示）。
- **手機上的機櫃圖**：比螢幕寬時可以左右拖拉看到右半邊；「正面/背面」按鈕不再凸出卡片左邊。
- 位址範圍表格的欄寬（範圍文字不再蓋到用途標籤、名稱欄不再被擠成一行一個字）；上線判定的證據來源各列對齊。
- CI 的後端測試終於會跑且全綠（CI 金鑰格式、少裝 rdp-freerdp、測試庫 fsync、pytest 外掛載入順序）；ENCRYPTION_KEY 格式錯誤時講清楚要什麼、怎麼產生。

## [0.6.48] - 2026-09-26

### 新增
- **guacd 主控台引擎（RDP/VNC/SSH，選用）**：可以在「管理 → 系統設定」逐協定改用 guacd（Apache Guacamole 的伺服器端），
  內建引擎仍是預設。帳密由伺服器交給 guacd、不經過瀏覽器；SSH 主機金鑰一樣首次確認後釘選，guacd 必須對得上（不符時明確顯示
  「主機金鑰不符」，不是 guacd 的「Aborted. See logs.」）。SSH 走 guacd 時中文輸入法可用、Ctrl+Shift+C/V 複製貼上。
  guacd 由 jt-ipam 替每個支援中的 OS 版本預編（Debian 12/13、Ubuntu 22.04/24.04/26.04），`jt-ipam.sh install|upgrade --with-guacd`
  安裝，以只綁 127.0.0.1 的 `jt-ipam-guacd` 服務執行；`doctor` 與「系統診斷」會檢查它。預編檔的 GitHub release 發佈後才能線上安裝，
  在那之前 `--with-guacd` 會明確說「沒有列在 SHA256SUMS」而不安裝（離線可用 `--guacd-tarball`）。
- **VNC 可以帶帳號**：macOS 螢幕共享、UltraVNC MS 登入、VeNCrypt 帳密等要求帳號的 VNC 伺服器，在連線表單的「帳號」欄填入即可
  （需要 guacd 引擎；內建引擎只支援密碼，填了帳號會明講要改用 guacd）。帳號欄空著連到要帳號的伺服器，會直接說「請填帳號」。
  已存的 VNC 帳密可以沒有帳號；以前塞進去的佔位值「vnc」由 migration 0154 清掉，不會被當成帳號送出。
- **主控台狀態列標出這次用的引擎**（aardwolf/FreeRDP/guacd/內建），一眼看出是哪一個在連。
- **OCS 也可以「限定子網路範圍」**（比照 Wazuh 等整合）：同步時只跟範圍內 IP 的 MAC 比對，重疊網段裡另一個單位剛好有同一個
  MAC 的記錄（例如複製出來的 VM）不會被寫到。空＝全域，既有設定行為不變。
- **IP 詳細頁的防火牆規則/所屬別名/NAT 點得進去**：點一列就帶到該廠牌的規則或別名頁（OPNsense、pfSense、FortiGate、
  Palo Alto、MikroTik）或 NAT 頁，選好那一台、只顯示那一筆；上方提示可「顯示全部」，那一筆已經不在時會講可能的原因。
- **異常偵測可以篩選**（IP/主機名稱/MAC/說明）：同一個關鍵字套用到所有分類，頁籤數字變成「符合/全部」，一眼看出某個 IP 出現在哪幾類異常裡。
- 頁面載入診斷：每次載入頁面時記下是怎麼開始的（一般開啟/重新整理/上一頁、分頁是否曾被瀏覽器捨棄、預先轉譯），只寫進後端日誌，
  用來查「從別的分頁切回來頁面會重新載入」。

### 修正
- **RDP/VNC 不再標示 Beta**（狀態列、連線表單、IP 編輯表單、連線管理的類型篩選、文件）。
- **VNC 密碼錯誤不再說成「連不到主機」**（guacd 引擎）：guacd 對兩者回的是同一個狀態碼；現在 guacd 失敗後才自己試 TCP 分辨，
  說得出是「帳號或密碼錯誤」還是真的連不到。不在連線前先探：TigerVNC 等會把「連上就斷」算成一次認證失敗，幾次就封鎖來源。
- 這台 Python 沒有 aardwolf、內建 VNC 引擎無法使用時，錯誤訊息會指出可以改用 guacd。
- **「未裝 Agent 的 IP」跟著整合的限定範圍走**（Wazuh 與 OCS）：限定了子網路，範圍外的機器本來就不歸這套 Wazuh/OCS 管，
  以前卻照樣列成缺口。現在只列啟用中整合範圍的聯集；只要有一個整合沒設範圍就維持全域。畫面會註明「只列整合設定的限定子網路範圍」，
  AI 對話的 wazuh_missing_agents 沒帶網段時也照同一規則。
- **IP 詳細頁的防火牆規則/所屬別名/關聯 NAT 改成表格**：以前一條規則擠成一行字，來源、目的、說明長短不一，上下對不齊。
  現在欄位對齊、有表頭，放行/阻擋用顏色區分，滑過有整行光棒；三張表欄位順序一致（廠牌、設備名稱在前），前兩欄上下也對齊；
  各區塊標題加上色條，分得出區塊；窄螢幕可左右捲動。
- OPNsense 規則頁只載入前 500 條（超過的看不到）；網址帶防火牆（?fw=）進來時表格是空的（例如從 NAT 頁的別名連過去）。

## [0.6.47] - 2026-09-25

### 新增
- **匯出 PFX 會先問保護密碼**：PFX 內含私鑰，以前畫面匯出一律不加密碼（後端支援，畫面沒有地方填），任何人拿到檔案
  都打得開。現在選 PFX 會跳出視窗設定密碼（輸入兩次；留空仍可匯出，但會警告）。

### 修正
- **noVNC 的「已存的 PVE 憑證」下拉顯示成一串 UUID**：勾「記住此帳密」連線失敗回到表單就會看到，因為存完沒有重新載入清單。
  BMC 主控台同樣補上；六個主控台加了守門測試。
- **PVE 主控台登入失敗分得出原因**：realm 打錯會列出 PVE 上有哪些 realm；帳密被拒會講出是哪一台 PVE、用哪個帳號，並提醒要的是
  Proxmox VE 的帳密、不是這台 VM 自己的；用已存帳密被拒會點名是哪一組；連不上會講底層原因（連線被拒/逾時/憑證）。
  以前 PVE 連不上時前端比後端先放棄等待，畫面只剩「取得連線票證失敗」。
- **PFX 密碼不再放在網址參數**（會被寫進存取日誌與瀏覽器歷史；0.6.43 的 ZAP 登入後掃描抓到）：改用 POST、密碼放在 body，
  網址帶密碼的 GET 直接拒絕。
- 下載類請求出錯時看得到後端講的原因（以前一律「伺服器錯誤」）。
- **層架照實物比例畫**：拿掉每層最高 160px 的上限（寬度沒跟著縮，放在上面的設備看起來比實物扁），層架寬高改用同一個比例，
  KALLAX 的格子是正方形、外框四邊一樣厚；角鋼層架一層 518mm 不再只畫一半高。機櫃維持原本的畫法。
- **OCS：舊版 agent（2.4.2 以前）裝在 LXC 容器裡對不上 IP**：它把容器的網卡標成虛擬，jt-ipam 全部篩掉。全部都是虛擬網卡時
  改用其中有 MAC、有 IP 的那幾張。
- 憑證表格的圖示按鈕加上可讀名稱（螢幕報讀）。
- 機櫃頁的「機房平面圖」卡片有了跟其他卡片一樣的標題列（以前標題寫在內文裡）。
- 憑證下載的 GET 端點不再在 API 文件裡公布 `password` 參數（帶了仍會被拒絕；0.6.47 的 ZAP 登入後掃描照文件送了它）。
- 安裝/升級關卡的測試容器可指定 Debian 與 PyPI 鏡像站（`APT_MIRROR`/`PIP_MIRROR`）。

## [0.6.46] - 2026-09-24

### 新增
- **子網路內的位址範圍（集區）**（GitHub issue #40）：用起迄位址定義 DHCP 集區、保留範圍，不必是
  一個 CIDR（例如 .181～.250），子網路維持 CIDR。子網路頁列出每段範圍的大小、已用、下一個可用位址
  （點一下就用它新增 IP），位址圖用色線標出範圍。用途是 DHCP 集區的範圍也算進「在 DHCP 範圍內」、
  DHCP 集區使用率、DHCP 範圍清單與 AI 工具。範圍必須在子網路內、彼此不重疊；新增、修改、刪除都有
  稽核，系統搬移會一起帶走。
- **角鋼層架**：台灣最常見的免螺絲角鋼層架。40mm L 型立柱連整排葫蘆孔、每層一條鋼橫桿加 9mm 夾板；
  市售最常見的 90×45×180 公分四層等五種尺寸一鍵套用，黑、白、鍍鋅三色。
- **IKEA KALLAX**：一格一格畫，外框比內隔板厚、直接落地；選格數就帶入 IKEA 的實際尺寸。
- **LackRack**：IKEA LACK 邊桌當 19 吋機櫃，一張 8U、疊幾張都畫得出來；桌面上也放得了設備。
  桌腳與桌面都是 50mm，每個邊都有輪廓線。
- 機架多了「顏色」欄位（上面三種型態才有）；畫面、SVG/draw.io 匯出、對外嵌入共用同一份配色。
- **機櫃圖畫出兩側的走線空間**（依外寬，從 465.1mm 孔距量起），以及**有厚度的頂板與底座**
  （頂 50mm、底 75mm，以前只有一條線）。
- **機房整排共用一條工具列**：獨立卡片與合併卡片都有正面/背面、顯示大小、匯出，一拉整排一起縮放、
  仍站在同一條地板線上。以前整排並列時沒有顯示大小，獨立卡片連正背面與匯出都沒有。
- RDP 的 FreeRDP 引擎支援 **FreeRDP 3**（Ubuntu 25.10/26.04 只剩 freerdp3-x11）；安裝腳本依系統挑套件。

### 修正
- **沒接 LibreNMS 就偵測不到 IP 衝突**（GitHub issue #41）：偵測器只讀 LibreNMS 寫的 ARP 表。現在
  掃描代理與防火牆 ARP 表（動態項目；DHCP 租約、VPN、靜態 ARP 不算）看到的 IP/MAC 也是依據，
  不受 MAC 來源優先序影響；依據帶子網路，重疊網段不會互相誤判（migration 0152）。另外抓 MAC 在同樣
  兩個位址之間來回切換（24 小時內 3 次以上）：掃描代理每輪只看得到一個 MAC。表格列出依據、切換
  次數與每個 MAC 是誰看到的，順帶修好 IP 衝突的廠商與「本地管理/隨機」標記一直沒顯示的問題；
  AI 工具講出偵測範圍，沒有資料時說「無法判定」而不是「沒有衝突」。
- **遠端主機結束工作階段時畫面什麼都沒說**（GitHub issue #42）：RDP/VNC 現在會說「遠端主機結束了這個
  工作階段」；RDP 還沒出畫面就被結束時，列出常見原因（遠端登入權限、遠端桌面授權或連線代理、工作
  階段已滿）並建議改用 FreeRDP 引擎，它會顯示伺服器給的原因。
- **在 OpenAI 相容服務上，AI 巡檢的推論模型把輸出額度全用在思考上**（GitHub issue #36）：自架端點
  現在會送 `reasoning_effort: "none"`（llama.cpp b10434 起）與 `chat_template_kwargs.enable_thinking=false`、
  `thinking_budget_tokens: 0`（較舊版本）；被思考截斷時講清楚，不再是「（空回應）」。
- **aardwolf 裝不起來時講清楚原因與出路**（GitHub issue #39）：安裝腳本、RDP/VNC 錯誤訊息、系統設定
  都說出這台的 Python 版本（aardwolf 只有 3.9–3.13 的 wheel），並指向 FreeRDP 引擎。
- **FreeRDP 引擎每斷一次線可能留下 xfreerdp 與 Xvfb 行程**：抓畫面的 ffmpeg 卡在寫滿的管線上，收的
  時候永遠等不到它結束。現在先關管線、每次等待都有時限。
- **IP 詳細頁的關係圖左右顛倒**：現在與裝置頁、儀表板同一個方向（實體在左、邏輯在右）。
- **LackRack 桌腳比桌面細、沒有輪廓線**：以前只畫耳朵外面露出來的那 34mm，最下面那段桌下空間也像
  突出去。
- 800mm 的機櫃把設備畫成 1.66 倍寬；機櫃最下面那一 U 的編號掉進底座；LackRack 桌腳壓到圖例；
  單櫃檢視改了設定要重新整理才會換；KALLAX/LackRack 上的裝置名稱沒置中；工業機櫃的立柱從來
  沒畫出來；換成 IVAR 時層數不會跟著換。
- 「層數調整」搬進機櫃設定視窗，做完會重新載入表單（不會在按儲存時把舊層數蓋回去）。
- 繁中用詞：pool 一律「集區」（DHCP 集區、位址集區、連線集區）。

## [0.6.45] - 2026-09-24

### 新增
- **OCS 整合頁有了跟 Wazuh 一樣的頁籤**：整合主機、代理數、以及從來沒被 OCS 盤點過的
  （有主機名稱的）IP。代理數是一台電腦一筆，它的幾個 IP 列在同一行：實機一輪同步是
  16 台電腦對到 65 個 IP，直接數 IP 會把代理數多算好幾倍。
- **「未裝 Agent 的 IP」可以依區段、子網路、單位篩選**，Wazuh 與 OCS 兩頁都有。選了區段後
  子網路選單只列該區段底下的，提示列顯示「篩選數/總數」，匯出也跟著篩選。每筆的單位依
  權限階層判斷：IP 自己掛的，否則子網路的，再否則區段的。

### 修正
- **IP 詳細頁從來沒顯示過 MikroTik 的 address-list**，引用它的規則（`list:<名稱>`）也因此
  反查不到：單一位址被拿去跟「成員清單」逐字元比對。
- IP 詳細頁的「所屬別名」改成跟上面的防火牆規則同一種排法：獨立的灰色小標題、每筆一行、
  廠牌在前，並寫出是哪一台防火牆與別名說明。兩台路由器剛好有同名清單時，不再被合併成一筆。
- OCS 代理版本顯示成「Unix 2.10.0」，不再是版本號被截掉的長字串；完整字串在滑鼠提示裡。
- 文件站的「內建掃描代理」「憑證保管與派送」「瀏覽器連線管理」三張卡片精簡到跟其他卡片
  差不多的長度。

## [0.6.44] - 2026-09-23

### 修正
- **在 OpenAI 相容服務上手動執行 AI 巡檢一律失敗**（GitHub issue #36）：「6/6 批分析失敗：
  （空回應）」，排程執行卻正常。手動執行走串流，而串流解析直接把每一行交給 JSON 解碼器；
  SSE 的每一行是 `data: {...}`，全部解析失敗、被靜靜跳過：模型其實有回答，是我們丟掉的。
  感謝回報者精確的分析。
- **AI 對話在 OpenAI 相容服務上從來沒有呼叫工具。** 同一個解析問題：內容與工具呼叫都沒有
  進來，對話就走「不帶工具直接作答」的後援（有回答，但沒有查任何資料）。現在分段送來的
  工具呼叫會接起來、工具結果帶上嚴格服務要求的 `tool_call_id`，也不再把 Ollama 專屬的
  `options` 送給 OpenAI 端點。
- **對話泡泡永遠顯示「本地 Ollama」**（GitHub issue #37）。現在依實際設定的服務顯示；查詢模型
  資訊時，OpenAI 相容服務也不再去打 Ollama 的 `/api/show`。

### 變更
- **機架設定視窗把「種類」排在最前面**（GitHub issue #35）：層數、編號方向、層板厚度與每層
  高度的意義都取決於它。
- **IP 清單的 MAC 欄顯示廠商**（GitHub issue #38），放在 MAC 下方，跟 IP 詳細頁一致。

## [0.6.43] - 2026-09-23

### 安全
- **刪除帳號會讓稽核雜湊鏈斷掉。** `audit_logs.actor_user_id` 原本有外鍵指向 `users`、
  設定為 `ON DELETE SET NULL`，刪帳號時資料庫會自動改寫這個人的稽核記錄（actor 變成
  NULL），原本的雜湊重算不回來，驗證就報「中斷」：一個正常的管理操作，看起來跟竄改一模
  一樣。外鍵已拿掉，並加上資料庫觸發器拒絕對 `audit_logs` 的任何 UPDATE 或 DELETE：程式
  的任何路徑、外鍵串連或誤操作都改不動稽核記錄。系統匯入也不再匯入稽核記錄（匯出檔本身
  仍保有來源機器的那份）：合併模式以前會覆寫同 id 的記錄，取代模式會整批清空。
  驗證基準點之前那 1,955 筆長期驗不回來的記錄，查明也是同一個原因：actor 全部是
  NULL，是測試帳號被刪除（且沒有留下刪除記錄）所致；不是竄改，但原本的帳號 ID 已無法還原。

### 新增
- **文件站多了層架專區。** 很多中小企業、實驗室與分公司的設備其實放在鍍鉻層架或 IKEA IVAR
  上，所以層架有了自己的一段：各種型態能做什麼、兩座實際在用的層架與層架設定畫面的截圖，
  三種語言都有。核心功能卡片、機櫃畫面說明與功能總表也一併提到層架。
- 示範資料多了一間實驗室，放同樣兩座層架（名稱是虛構的）；文件截圖腳本可以只截某個元素、
  逐張設定視窗大小，而且整排比畫面寬時會直接報錯，不再靜靜地把右邊切掉。

### 修正
- **從 IP 頁開主控台新分頁後，切回原頁整頁變黑**（macOS Chrome 回報）。主控台分頁留著
  `window.opener`，Chrome 就把兩個分頁放在同一個渲染程序。現在所有主控台分頁（SSH、SFTP、
  RDP、VNC、noVNC、BMC）都以 `noopener` 開啟，並加上檢查：開新分頁的 `window.open` 沒帶
  `noopener` 就會失敗。彈出視窗保留 opener，同名視窗才能重複使用。
- **還沒擺上平面圖的機櫃很容易被忽略。** 未擺放托盤原本在平面圖下方、灰色虛線小按鈕，平面圖
  一高就在畫面外。現在移到平面圖上方、琥珀色並顯示數量；淺色主題下的文字改用深琥珀，才讀得
  清楚。
- 層架卡片的標題寫著「機櫃：」，而且各語言都用半形標點。層架現在會寫「層架」，標點也跟著
  語言走。

## [0.6.42] - 2026-09-22

### 新增
- **插入或刪除某一層，上面的裝置整批跟著移。** 層數建錯以前只能一台一台搬。現在會先把要
  發生的事完整預覽出來；要刪的那一層上還有東西（或有裝置跨過它）就直接擋下來，不自動刪
  也不自動縮；做完回一個「復原」，照著送回去就還原。
- **層位挑選器看得到每一層被占住哪裡。** 每一列多一條小地圖，照實際位置畫出已占用的那一
  塊，虛線是這台會放進去的位置。只列名字看不出「一層只被占了一半」，而那正是層架跟機櫃最
  大的差別。
- **嵌入模型可以設獨立位址**（GitHub issue #33）。對話與嵌入模型常常分開部署；留空就沿用
  主要位址。

### 修正
- **匯出畫的還是舊的機櫃模型。** 圖高變成幾萬像素、整張幾乎全白：並排對齊的基準早就從
  「U 數」改成像素，匯出那支還拿它去乘固定列高。而且匯出自己另寫了一份幾何，層架改版完全
  沒進去：沒有層板、每層一樣高、並排的兩台互相蓋住（它讀的還是幾個月前就被取代的欄位）、
  層內疊放沒有、站在頂板上的那台整個不見。幾何現在只留一份，單櫃與整排共用，吃的是跟畫面
  同一組像素值。側架也改成只到最上面那片層板，跟畫面與實物一致。
- **裝置頁的機櫃縮圖比例不對。** 縮圖模式只壓列高，寬度、層板厚度與調整孔間距都留在原尺
  寸。改成整張等比縮放：量到的長寬比從 1.45 變成 3.94，與完整檢視一致。
- **AI 會講出資料裡根本沒有的位址**（GitHub issue #34）。工具查無結果時，小模型自己編了看
  起來很像的範例；工具有資料時，模型也可能在轉述時抄錯。三道確定性的守門：`list_anomalies`
  查無結果時明講而不是回一疊 0；工具例外帶上底層原文（偵測器炸了以前跟「沒有資料」長得一
  模一樣）；答案裡每個位址都與該輪的工具結果對帳，對不上的在答案後面列出來。
- **AI 與 MCP 跟上層架模型。** `list_racks` 回機架型態、以層還是 U 計、逐層高度、頂板上方
  那個位置，以及哪幾列還有空間；以前一層被占了一半就當成滿的。`list_devices` 與
  `get_device` 補上列內位置，同一層的兩台不再是同一個位置。
- 逐層高度的編輯順序是由下往上，機櫃圖卻是由上往下，要改「最上面那一層」得往清單最下面
  找。編號方向移到層數設定之上，兩個選項也改成直接講第 1 層在哪一端。
- 層架不再講「U 位」：空位提示、層位挑選器、放入裝置視窗都改成講層；挑選器也補回最上面那
  片板**上面**的位置（那個位置在圖上看得到，卻選不到）。
- 並排的機櫃現在站在同一條地板線上。原本的基準是由資料推算的，差距正好是外框的邊框與內
  距，而那是逐型態不同的。
- 木質層架背面的交叉支撐桿被右側架擋住、卻畫在左側架上面。
- 嵌入網址在存檔前就複製得到，貼出去是 404，看起來像功能壞了。

## [0.6.41] - 2026-09-21

### 新增
- **層架現在真的像層架，不再只是換了標籤的機櫃。**
  - **最上面那片板的上面也放得了東西。** 層架沒有天花板，頂板的上面本來就是一個放設備的
    位置；畫面上是編號層之上的「頂」那一列。
  - **一層裡可以上下疊放，也可以不放滿。** 裝置現在會記錄它用掉這一層多少高度、以及放在
    哪個位置，與橫向共用同一套「起始格 + 跨幾格」模型，所以兩台可以共用一層，上面還能
    留空。
  - **層板厚度與離地高度可以設定。** 層高填的是層板之間的淨空高，所以層板本身與最下層板
    離地的高度是另外計入的。
  - **IKEA IVAR 預設**：一鍵帶入 179 公分側架、18mm 層板與層高；松木側架也照實物規格畫出
    32mm 孔距、7mm 孔徑的調整孔。

### 修正
- **側架不再畫到頂板上方。** 層架的頂端是開放的：這正是東西放得上去的原因。
- 放在頂板上的裝置被判定「超出機櫃範圍」，**整台都沒畫出來**。
- 同一層疊放的兩台被誤報為重疊。重疊現在還要求垂直區間也相交。
- **由下往上編號時，開放的頂端那一列被畫到最下面**：那是地板不是頂板。
- 「各層高度不同」的開關渲染成一行純文字：它用的元件從來沒被 import，而 Vue 不會把這件事
  當成錯誤。現在有一條檢查會掃過所有範本。

## [0.6.40] - 2026-09-21

### 新增
- **層架的每一層可以有各自的高度。** 實際的層架（IKEA IVAR、鍍鉻層架）層板本來就一層一層
  可調，常見裝法是最下面留高一點。現在機架可以存逐層高度；不開就是整台同一個層高，跟以前
  完全一樣。示意圖、跨多層裝置的方塊高度、交叉支撐桿的跨距，全部依實際高度計算。

### 修正
- **儀表板使用率點某一台機櫃，現在會直接開那一台**，不再只是跳到機櫃頁停在預設機櫃。
- **機櫃工具列的正面/背面與匯出按鈕對齊了。** 兩顆按鈕的 line-height 不同又靠文字基線定位，
  所以差了約 2px。
- 網頁版立面圖也會畫**頂板**（原本只有 SVG 匯出有），少了它層架看起來像少一層。

## [0.6.39] - 2026-09-20

### 新增
- **機櫃型態新增「木質層架」**（松木側架，如 IKEA IVAR）。示意圖把它最好認的地方都畫出來了：
  松木側架與上面整排的調整孔、松木層板，以及背面的鋼製交叉支撐桿，依說明書「每隔一層一支」
  從最底下那格起算，而且畫在層板後面，空層才看得到它。寬度與深度的快捷值用 IVAR 實際的層板
  尺寸（寬 42/83 公分、深 30/50 公分）。

## [0.6.38] - 2026-09-20

### 新增
- **機櫃可以選型態了**（機櫃 → 新增/編輯 → 種類）：標準伺服器機櫃、工業機櫃、一般層架、
  鍍鉻層架。型態會決定寬度與層高的預設值、列是以 U 還是以「層」計，以及示意圖怎麼畫：
  鍍鉻層架畫的是圓管立柱與每一層的套環，一眼就認得出來。

## [0.6.37] - 2026-09-20

### 新增
- **支援非標準機櫃與層架**（[#30](https://github.com/jasoncheng7115/jt-ipam/issues/30)）。
  機櫃可以填實際外寬與每層高度（mm），立面圖就依這個比例畫，不再一律當成 19 吋、1U。
  留白就是原本的標準尺寸，既有機櫃不受影響。

## [0.6.36] - 2026-09-20

### 新增
- **同一列最多可以並排 6 台裝置**
  （[#31](https://github.com/jasoncheng7115/jt-ipam/issues/31)）。原本寬度只有整列/靠左/
  靠右三種；現在裝置記的是「從第幾格開始、跨幾格」，二分之一、三分之一、四分之一、
  五分之一、六分之一都表達得出來。既有的靠左/靠右資料會自動轉換，位置不變。

## [0.6.35] - 2026-09-19

### 新增
- **OCS 盤點資料現在 AI 對話與 MCP 也問得到。** 新增 `list_ocs_computers` 工具，回作業系統、
  資產標籤、代理版本、最後盤點時間與最新幾筆備註；`get_ip_detail` 也一併帶出 OCS 欄位。
  問某個網段要帶 `subnet_cidr`（回應會註明範圍與總數），或用 `stale_days=N` 找出超過 N 天
  沒被盤點的資產。唯讀，且與其他基礎設施工具套用同一套可見性規則。在此之前，其他整合都
  問得到，只有 OCS 問不到。

### 變更
- **IP 上的 OCS 盤點時間可以點了**，會開啟該裝置頁並直接捲到它的 OCS 卡片，短暫標示。

## [0.6.34] - 2026-09-19

### 新增
- **裝置頁每張外部整合卡片都有「在 ⋯ 檢視」按鈕**，直接開啟該裝置在來源系統中的頁面
  （LibreNMS、Wazuh、Proxmox VE、OCS）。連結由後端依各整合已設定的網址與該裝置在對方
  系統的識別碼組出來。
- **OCS 卡片新增資產標籤、代理版本與最新幾筆備註**，並加上一行說明：OCS 是透過網卡 MAC
  比對到既有的 IP。

### 修正
- **DMI 佔位字串不再被當成硬體資料。** 主機板沒燒 DMI 值時會回報「To Be Filled By O.E.M.」
  這類字串，有時還黏在真值前面。現在會去掉前綴；裝置上若已經存了佔位垃圾，會換成真值，
  來源也沒有真值時則清空。手動填寫的值一律不動。

## [0.6.33] - 2026-09-19

### 新增
- **連接埠匯入的過濾規則可以設定了**（系統設定 → 裝置連接埠）：一個總開關，加上一份可編輯
  的名稱樣式清單，並預先帶入預設值。

### 修正
- **來自 OCS 的文字不論哪種語系都能正確還原。** 代理回報的一律是 UTF-8，所以當 OCS 的資料庫
  不是 UTF-8 時，文字會以雙重編碼的形式送達而變成亂碼。這是單一且無歧義的損壞，現在繁體
  中文、簡體中文、日文、韓文都能一致還原。JSON 解碼也不再盲信宣告的字元集，回應不是合法
  UTF-8 時會保留原始位元組而不是掉字。

## [0.6.32] - 2026-09-19

### 新增
- **裝置頁新增 OCS Inventory 卡片**（作業系統、最後盤點、序號/型號/廠牌）。

### 修正
- **Windows 的偽網路介面不再塞爆裝置連接埠清單。** 從監控整合匯入連接埠時，會把 Windows
  透過 SNMP 吐出的 NDIS 過濾器、WAN Miniport 與通道介面一起拉進來（`ethernet_3`、
  `wireless_0`、`ppp_32769` ⋯），其中多數還複製了實體網卡的 MAC。現在這些會被略過，先前
  輪詢拉進來的也會一併清除，但只清「沒有接線、也沒有穿透對應」的，手動建立的連接埠一律
  不動。實體交換器與 Linux 的埠名不會符合這些樣式，不受影響。

## [0.6.31] - 2026-09-18

### 變更
- **OCS 整合頁對齊其他整合頁的樣式**：側邊選單改為「整合 OCS」（與整合 DNS/Wazuh… 一致）；
  列表操作欄改用 icon 按鈕（tooltip 帶文字），與 Proxmox VE/防火牆等整合頁一致。

## [0.6.30] - 2026-09-18

### 修正
- **OCS 代理回報的作業系統現在會蓋過掃描代理的 nmap 指紋猜測。** 第一版把 OCS 的 OS 寫進
  掃描代理的 `os_guess` 欄位、且只在空值時寫，於是被 nmap 誤判成「Windows XP」的 Win11
  機器,OCS 的正確「Windows 11」反而蓋不過去。改成獨立的 `os_ocs` 欄位,經 OS 來源優先序
  排在掃描代理之上(agent 實際讀取的 OS 遠比指紋猜測可靠),不再污染掃描代理欄位。

## [0.6.29] - 2026-09-18

### 新增
- **OCS Inventory NG 整合（第一階段：資產身分）。** 從 OCS 拉端點與伺服器的盤點資料（
  主機名稱、作業系統、網卡 MAC、序號/型號/廠牌、最後盤點時間），補上本專案
  過去唯一沒有自動來源的一塊（PC 與實體伺服器的資產）。**唯讀、不會更動 OCS；
  只用 MAC 比對既有 IP，絕不自己新建 IP，同一 MAC 對到多台時視為不明確不猜。**
  管理 → OCS 資產盤點可新增多套（不同客戶/站點）、測試連線、手動或排程同步。
  - 帳密**選用**（OCS REST 預設無驗證）；連線診斷會主動測「沒帶憑證連不連得到」，
    連得到就警告這套 OCS 是無認證對外。
  - 增量依版本能力自動判定：2.11 用 `lastupdate`、2.10 走全量分頁。
  - 軟體清單開關**預設關**（每台會從約 2 KB 膨脹到約 80 KB）。
  - OCS 盤點時間是顯示用、**不進上線判定**；過期盤點不會覆蓋較新來源或裝置序號。

### 修正
- **機櫃圖：整台佔滿整格的裝置，名稱卻在半格處就被「…」截斷**（GitHub #32）。
  名稱寬度改用裝置的實際寬度，不再套用半 U 的固定上限。

### 註記
- 資料庫異動：新增 `ocs_servers` 表與 `ip_addresses.last_seen_ocs` 欄位（升級自動套用）。
  **安裝與升級不需其他調整**：沒有新套件、新服務或新對外設定（OCS 連線是既有的
  安全對外請求機制）。

## [0.6.28] - 2026-09-18

### 修正
- **同時連線的兩個人會看到彼此的主控台畫面。** FreeRDP 引擎為每條連線開一個自己的虛擬
  螢幕，但判斷「這個螢幕編號是不是我的」只看了 socket 檔案存不存在。三條連線同一瞬間
  進來時，三個都看到鎖檔還不存在、三個都去搶同一個編號，只有一個搶得到，輸的兩個卻
  看到贏家建的 socket，就拿著**別人的螢幕**繼續跑。現在改用 X 鎖檔裡的 PID 跟自己起的
  行程比對，那是唯一能證明擁有權的東西；掃描起點也打散，減少互搶。
- **密碼是對的，卻被告知「帳號或密碼不正確」。** 兩條連線同一瞬間開始交握時，被控端會
  讓其中一條失敗，而且回的話不一定一樣：有時是安全層協商失敗，有時直接是登入失敗。
  現在交握會排隊（跨行程，多個 worker 也擋得住）。**刻意不用「失敗就重試」**：重試等於
  把憑證再送一次，在有鎖定政策的目標上那是拿使用者的帳號去換一次失敗登入。
- **三種完全不同的連線失敗都講同一句錯話。** 連接埠沒人聽、那個埠上不是 RDP、位址不通，
  全被說成「被控端拒絕了這組畫面參數（解析度或色彩深度）」，使用者照著去查解析度
  永遠查不到。原因是判準選了一行**任何失敗都會印**的訊息。現在四種失敗各講各的，
  底層原文也不再從半個時間戳中間切開。
- **用 FreeRDP 引擎時，非 ASCII 字元會安靜消失。** xfreerdp 是用固定的按鍵對照表把鍵盤
  事件翻成 RDP 事件，沒有 Unicode 鍵盤通道：中文、日文送不出去，而且一聲不響，
  使用者只會以為鍵盤壞了。現在會明確提示「請改用貼上」（剪貼簿那條路實測連中文都進得去）。
  同時修掉一個更糟的情況：AltGr 階的字元原本會被當成 Shift，敲出**使用者沒有輸入的字元**。

### 變更
- 疑難排解頁的「遠端主控台」章節補上兩則：FreeRDP 打不出中文怎麼辦；以及 GNOME 遠端登入
  連過幾十次之後只剩黑畫面（被控端累積了收不掉的登入畫面工作階段，含偵測與清理指令）。

- **IP 詳細資料裡「最後出現」那一組標籤對齊。** Wazuh 那一格原本寫「Wazuh 代理 keep-alive」，
  與旁邊的「最後出現（掃描代理）」「最後出現（LibreNMS）」放在一起像是別的東西；同一組資料
  應該用同一個句型。順手把那一組的半形括號改成全形（三種語言都調整過，並加了守門測試）。

### 註記
- 無資料庫異動；**安裝與升級不需調整**（沒有新套件、新單元或新設定）。

## [0.6.27] - 2026-09-17

### 修正
- **RDP 主控台上會看到兩個游標。** FreeRDP 引擎抓畫面時把游標一起烘進每一張畫面，
  而瀏覽器本來就會在畫面上畫自己的游標：同一個點上兩個游標，看起來就是「游標有偏移」。
  而且烘進去的那一個根本不是被控端的游標，是**主控端這邊** X 的游標；被控端沒有送過
  指標更新時，那會是 X11 的預設圖形，形狀與遠端無關。現在不再畫它：兩個引擎的行為一致，
  而且指標在空白處移動不再產生任何畫面更新。
- **畫面最右邊一欄永遠是黑的，而且愈靠右點得愈不準。** RDP 的桌面寬度必須是偶數，
  奇數的要求會被捨掉一格；畫布卻是照「要求的」尺寸開的，於是多出一欄永遠不會被畫到，
  座標換算的比例也差了那一格。引擎現在回報它實際拿到的尺寸，畫布照那個開。
- **FreeRDP 引擎在正式環境會被系統呼叫過濾器直接殺掉。** Xvfb 需要四個後端自己用不到的
  呼叫，而過濾器的預設動作是**殺掉**行程而不是回錯誤，所以它瞬間消失、一句話都沒留下，
  畫面上只剩「找不到可用的虛擬顯示」。安裝與升級腳本現在會在選用 FreeRDP 引擎時，
  一併裝上對應的 systemd 設定；沒有選用的站台維持原本較緊的過濾器。

### 變更
- **疑難排解頁新增「遠端主控台」章節**（三語系）：連 xrdp 或 GNOME 遠端登入該選哪個引擎，
  以及 GNOME 那個「Session Already Running」對話框（按 Force Stop 沒有反應不是點擊沒送到，
  是 GDM 停不掉使用者已經在本機主控台開著的工作階段）。要接已登入的桌面請用「桌面共享」，
  不要用「遠端登入」。
- **文件站的四張截圖改用虛構資料重拍。** 原本那四張是從真實環境拍的，含內網網段、
  真實主機名稱與 MAC、客戶公司名稱。機密掃描讀不了圖片內容，淨化也改不了像素。
  ⚠️ 舊的圖仍然留在已發布的 git 歷史裡。

### 註記
- 無資料庫異動。**安裝與升級**：選用 FreeRDP 引擎的站台會多裝一個 systemd 設定檔
  （`/etc/systemd/system/jt-ipam-backend.service.d/freerdp.conf`），由腳本自動處理；
  預設引擎的站台不受影響。

## [0.6.26] - 2026-09-17

### 修正
- **FreeRDP 引擎在實際安裝的環境上起不了虛擬顯示。** systemd 單元帶 `PrivateTmp=yes`，
  服務拿到的是一個全新的空 `/tmp`，而 Xvfb 以非 root 身分**不會自己建** `/tmp/.X11-unix`；
  它會講出來，然後失敗。現在啟動 Xvfb 之前會先把那個目錄建起來。這個問題在開發環境
  重現不出來：那邊目錄本來就在，而且沒有沙箱。
- **那個失敗被回報成帳號密碼的問題。** 畫面上寫的是「連線/認證失敗（帳號、密碼、網域或
  NLA 設定）」，因為 FreeRDP 的錯誤被丟進了照另一個引擎的失敗樣態寫的分類器，把人指去
  查一個根本沒錯的密碼。現在 FreeRDP 的錯誤保留自己的說明，Xvfb 自己講的話也會一起帶出來，
  不再被丟掉。
- **FreeRDP 需要可寫的家目錄**，沒有的時候它回報的是「安全層協商失敗」：又是指向無關的
  方向。現在每條連線給它自己的臨時家目錄，引擎不再依賴服務的 HOME 怎麼設。已對「完全沒有
  可寫路徑」的沙箱驗證過。

### 變更
- **版本資訊頁會列出 FreeRDP 引擎需要的東西**（`xfreerdp`、`Xvfb`、`ffmpeg`、`xclip`），
  與既有的選用工具並列，各自標明套件名與用途。那一頁正是管理員用來確認「這台裝了什麼」
  的地方；引擎因為缺套件而連不上，應該在那裡看得到，而不是去翻日誌。有測試釘住這份清單
  與引擎實際檢查的相依不會各自漂移。

### 註記
- 無資料庫異動；安裝與升級不需調整。

## [0.6.25] - 2026-09-17

### 新增
- **RDP 主控台可以改用 FreeRDP**，在「管理 → 系統設定」選擇。預設仍然是 aardwolf。

  起因是客戶連不上一台跑 GNOME 遠端登入的 Ubuntu 24。決定性的對照：同一台、同一組帳密、
  同一個時間，FreeRDP 認證成功，我們的用戶端被回 STATUS_LOGON_FAILURE。原因在我們依賴的
  NTLM 函式庫沒有送出訊息完整性碼；MS-NLMP 規定伺服器的挑戰帶時間戳時用戶端就該送，而
  FreeRDP 的伺服器端會強制檢查：GNOME 遠端登入與 xrdp 用的都是它。Windows 目標從來
  不受影響，所以預設不動。

### 註記
- FreeRDP 需要 `freerdp2-x11 xvfb xclip ffmpeg`，約 150 MB 的 X 函式庫，**預設不安裝**：
  `install --with-freerdp` 會裝，站台若已選用該引擎則升級時自動補上，`doctor` 會報套件在不在，
  設定頁會列出缺哪些並附上安裝指令。
- ffmpeg 是用來抓畫面的，不是拿來做影片。在 Python 裡走 X 協定讀取畫面，1280x800 每張要
  334 毫秒，會把主控台壓在 2.8 fps；ffmpeg 的 x11grab 走共享記憶體，量到 47 fps。現在串流
  穩在設定上限 15 fps，畫面沒變時完全不送，移動游標時約 17 KB/s，而且會畫出遠端游標：
  那是原本的抓法看不到的。
- 剪貼簿重導**預設關閉**，除非管理者開啟了「控制端貼上」。FreeRDP 預設是開的，不處理的話，
  換引擎會把一條已經被關掉的通道默默接回去。
- 密碼經由標準輸入交給 FreeRDP，不進參數列：放在參數列的話，本機任何使用者都能從行程
  清單讀到。有測試釘住這一點。
- 輸入錯誤不再被吞掉。主控台原本把輸入迴圈裡的所有例外都壓下來，於是畫面還在跑、滑鼠鍵盤
  卻毫無反應，而伺服器端一行紀錄都沒有。現在每個會停下來等的步驟都會留下日誌。

## [0.6.24] - 2026-09-16

### 變更
- **主機名稱含查詢字的那台，現在排在只靠說明或擁有者命中的前面。** 主機名稱是這個物件的
  身分：打名字的人要的就是那台叫這個名字的機器。純看 trigram 相似度會反過來：
  「kappa5 小組」比「kappa5-web」短，分數反而高，於是「某某組負責的機器」排到「那台機器」
  前面。主機名稱的命中是給下限不是給上限，所以更好的命中（精確 IP、MAC）仍然在前面。

### 註記
- 無資料庫異動；安裝與升級不需調整。

## [0.6.23] - 2026-09-16

### 新增
- **全域搜尋可以搜說明、擁有者與備註了。** 用「別人寫在那台機器上的字」找機器（工單號、
  機櫃位置、負責的組別）原本什麼都找不到，那幾個欄位只能用眼睛看，不能拿來查。

### 修正
- **只靠說明命中的那一列會被安靜丟掉。** `description` 本來就在查詢條件裡，所以看起來
  有搜；但命中的字從來沒出現在結果的主標或副標上，而後面「有子字串命中就只留子字串命中」
  的篩選會把畫面上看不到查詢字的列整批濾掉。於是只要另外有任何一筆真的含查詢字，說明
  命中的那一列就消失了。現在靠說明/擁有者/備註命中的列會把命中的那段字顯示出來：
  既說明了它為什麼在清單裡，也讓它通得過那道篩選。

### 註記
- 備註刻意排最後：它是自由文字，某台機器的備註寫著「備援指向 203.0.113.9」，不代表
  使用者要找的是那台。備註只做子字串比對（不做模糊比對，否則自由文字會把雜訊推到前面），
  分數壓在其他命中之下。主機名稱、說明、擁有者仍照相似度互相競爭，維持原本的行為。
- 排序在 SQL 裡就先把強命中排前面，所以備註再多也不會把主機名稱的命中擠出筆數上限。
- IP 清單自己的搜尋本來就涵蓋這幾欄；缺的只有上方的全域搜尋框。
- 無資料庫異動；安裝與升級不需調整。

## [0.6.22] - 2026-09-16

### 修正
- **手動執行異常偵測不會再把舊帳說成新事故。** 排程與「執行偵測」按鈕共用同一句
  「IP 衝突：新增 {count} 筆」，於是人按下按鈕，會收到「新增 N 筆」，但那批其實躺在那裡
  好幾個月了。收到通知的人正是看這兩個字決定今晚要不要處理。現在兩者是兩句不同的話；
  另外總數本來就沒被帶進去，「（共 N 筆）」一直是空的，也一併補上。
- **有一則異常通知在畫面上顯示成自己的翻譯鍵。** 程式指著 `notif.anom_mac_flapping`，
  但三個語言檔裡都沒有這個鍵，於是「IP 頻繁更換 MAC」在通知鈴鐺裡就是那一串鍵的原文。
  少了鍵不會報錯，只會醜在使用者眼前。

### 變更
- **異常偵測的表格會翻譯了。** 四十六個欄位標題寫死在頁面的一份字典裡，從來沒走過 i18n。
  那些表格只有在跑完偵測後才會畫出來，所以介面切成日文時標題仍是中文，而既有的檢查
  一次都沒看到過。
- **防火牆規則劣化的說明會翻譯了**，包含那句會列出別名成員的。中文原字串仍然一起送：
  匯出與 AI 判讀那兩條路沒有瀏覽器的語言可問。
- **伺服器產生的顯示文字可以帶「另一個鍵」當參數了。** 通知用 `label_key` 指向類別名稱，
  十一個類別因此共用兩句話，不必各自維護一句幾乎一樣的。
- **十三個畫面、七十七則寫死的文字**改走 i18n：憑證派送的預覽、匯出格式、登入領域、
  事件規則的條件，以及 AI 工具名稱。工具名稱不只是換字（中文黏在一起、英文要空格、
  日文動詞在後），所以連組裝方式本身現在也是翻譯的一部分。

### 註記
- 無資料庫異動；安裝與升級不需調整。
- 掃描代理的安裝提示原本有兩份，而且已經不一樣了：只有其中一份提到裝 avahi-utils 會
  一併啟動守護行程、監聽 UDP 5353。現在合併成同一個共用模組。
- 舊的 `notif.anom_*` 鍵保留，並用測試釘住。已經發出去的通知存在資料庫裡、還指著那些鍵，
  刪掉會讓歷史通知變成鍵的原文。
- 三種語言都用真實瀏覽器看過，並為表格新增了一支端到端測試。

## [0.6.21] - 2026-09-16

### 變更
- **系統診斷頁會講讀的人的語言了。** 它是最後一個整片中文的畫面：33 個檢查項目，每一項都有
  標題、狀況與「該怎麼修」，而且全部在伺服器上組好，而伺服器沒有「當前語言」這種東西。現在
  每個檢查都帶代碼與參數，句子在瀏覽器裡組，與錯誤訊息、通知同一套約定。原本的中文保留為
  退路，沒有代碼的檢查會退回成跟以前一模一樣的字。

- **可下載的純文字報告也改在瀏覽器組。** 它原本來自 `/doctor/report`，那是在伺服器上把文字
  組好的，所以永遠是中文：貼進工單的報告，該是讀工單的人的語言。伺服器端那支保留給
  `curl` 與腳本用。

### 註記
- 無資料庫異動。
- `scripts/jt-ipam.sh doctor` 不受影響：它是這份診斷的另一半，在伺服器上給維運人員跑，
  本來就是英文。
- 三種語言都用真實瀏覽器看過。有兩件事只有瀏覽器看得到：後端行程還跑著上一版建置（那一頁
  自己用前端/後端版本檢查講了出來），以及我自己寫的中文殘留偵測把正確的日文誤判，
  因為它列進了日文也在用的漢字。

## [0.6.20] - 2026-09-16

### 修正
- **最後兩則對所有人都是中文的通知。** 稽核鏈驗證失敗，以及使用者自訂事件規則的退路文字，
  是僅存的兩處沒有帶翻譯鍵的 `push_notification()`；現在十個呼叫處全部都有。事件規則若作者
  自己寫了標題與內文就照原樣顯示：只有**我們的**退路句會跟著讀的人的語言。

- **稽核鏈告警用自己的顯示文字去重。** 它靠比對 `Notification.title == "稽核鏈驗證失敗"` 來
  抑制重複，所以只要那句話被改寫（翻譯、潤稿），抑制就會安靜失效，變成每輪都通知。現在改成
  比對穩定的識別鍵，同時也收舊標題，升級當下不會冒出重複通知。

- **儀表板的物件層級那一列換行時會壞掉。** 箭頭與它後面的格子原本是兄弟節點，換行時箭頭會留
  在上一列尾端指著空白；而 `flex: 1 1 0` 會把落單的那一格拉成整列寬（1280px 時是 974px）。
  現在每個箭頭屬於它的格子、跟著一起換行，格子也不會超過 260px。三種語言 × 五個寬度都量過。

### 修正（測試）
- **`seed_e2e` 現在會重設每個帳號存著的語言。** 幾乎每一支 spec 都用中文字串找元素，而語言是
  **存在帳號上**的偏好：任何看過日文或英文畫面卻沒還原的東西（某支 spec、臨時的量測腳本），
  都會讓下一次整套跑出現一大批「找不到元素」。那看起來像產品回歸，其實是上一輪留下的狀態。
  與既有的「忽略清單一定要重設」同一個道理。

### 註記
- 無資料庫異動。

## [0.6.19] - 2026-09-14

### 修正
- **官網首頁「物件層級」示意圖裡，日文標籤畫到框外。** 那張圖是手寫的 inline SVG，方框固定
  146px，而 **SVG 的 `<text>` 既不換行也不裁切**：放不下就直接畫過邊框。日文的
  「機房 / 地點」約需 166px，英文 "Virtualization" 也在擦邊。中文放得下，所以這個問題一直
  到有人去看日文版才被發現。

  標籤改成與另外兩種語言在這張圖裡一致的短講法（與 App 自己的日文用詞相同），三語都能用原本
  的字級放得下。另外加了一道量測：載入時與每次切換語言都量一次，放不下的自動縮到放得下；
  逐字手調字級的話，下次改字或加語言時會再壞一次。

- **通知對所有人都是中文。** 通知的資料模型早就帶著 `title_key`/`body_key`/`params`：
  前端有 key 就依讀的人的語言渲染，沒有才退回存起來的字。憑證與 IP 申請那些通知用了它；
  容量與健康檢查裡的 12 則（DHCP 集區、跳板金鑰、憑證來源、整合同步、代理失聯、系統檢查）
  從來沒用。真正的原因在更下一層：共用的 `_notify()` **根本沒有把 key 往下傳**，所以產生器
  就算想給也給不進去。由日文介面的通知面板顯示中文而回報。

  既有的通知列仍維持當初寫下的中文：通知是「某件事發生過」的記錄，不是可以事後重寫的範本。

- **不論哪種語言都顯示「3 分鐘前」。** `fmtRelative` 是自己串字串的，所以通知面板、API 權杖、
  對話歷程、備份清單裡的相對時間全都是中文。改用 `Intl.RelativeTimeFormat`：單複數
  （1 minute/2 minutes）與詞序是各語言自己的規則，手串的字串只可能對其中一種。

- **DHCP 集區通知把網段與範圍黏在一起**
  （`192.0.2.0/24192.0.2.150–192.0.2.200`）：兩個值中間沒有分隔，界線要讀的人自己找。

### 註記
- 無資料庫異動。

## [0.6.18] - 2026-09-14

### 修正
- **文件站的分頁標題在三種語言下都是中文。** 0.6.16 讓內文與截圖跟著讀的人的語言走，卻把
  文件本身的中繼資料留在原地：沒有任何腳本動過 `<title>`、`<meta name="description">` 或
  `<html lang>`，所以不管選哪一種語言，分頁標題、搜尋結果與分享預覽都是中文；而且送出去的
  HTML 寫 `lang="zh-Hant"`，但這個站的預設語言是英文。由使用者在 `?lang=ja` 的
  `view-source:` 中回報。

  六個多語頁面現在都帶著三語的標題與描述，並且跟其他東西一起切換。靜態值放**預設**語言
  （英文），這樣爬蟲與沒有 JavaScript 的讀者拿到的是一致的頁面，而不是中文標題配英文內容。
  `troubleshooting.html` 原本自己一套、不發共用的 `jtipam:langchange` 事件，現在也發了，
  全站共用同一個約定。

### 註記
- 無資料庫異動。

## [0.6.17] - 2026-09-14

### 修正
- **`upgrade` 印出「完成」的時候，站台還在回 502。** 重啟後端之後，腳本睡 4 秒再問 systemd
  「unit 是不是 active」，而 systemd 在行程被 exec 的那一刻就算 active，那遠早於 uvicorn
  載完應用程式開始接受連線。4 秒在閒置的機器上夠，在剛跑完前端建置之後不夠，而那正是
  `upgrade` 執行它的時機。管理員看到的是「Upgrade complete」加一個壞掉的站台。

  現在改成**連一條必須經過後端的路徑**，連到答話為止（最多 90 秒），連不到就明講並附上看
  journal 的指令。刻意不用 `/healthz`：nginx 自己就靜態回它 200，後端停著也一樣綠。

- **`install` 的自我檢查在精簡系統上會安靜跳過「有沒有人在聽」那一項。** 它用 `ss`，外面包了
  `command -v ss`，而容器與精簡雲端映像常常沒有 iproute2，於是這項檢查正好在「安裝問題真的
  會發生」的那種機器上消失。改成用連的，不是找有沒有人 bind。

### 新增
- **`scripts/test-upgrade.sh`：升級路徑自成一道發版關卡。** 全新安裝與升級幾乎不共用程式碼：
  `install` 從零開始，`upgrade` 從一台已經在跑舊版的機器開始，要 pull、對**既有資料**跑
  migration、重建、重啟而不弄丟站台。一個版本可以通過全新安裝那道關卡，卻把每個現有站台弄壞。
  這一版就是：上面那個 502 是這支腳本第一次跑就抓到的。

  它會在可丟棄的 systemd 容器裡裝上一個 tag、**在升級前先寫一列資料**、跑升級，然後檢查版本
  在前端與 `version.py` 兩邊都推進了、服務從 HTTPS 答得出話、那一列還在、以及 `doctor` 滿意。
  它可以指向本機儲存庫，這樣測到的是**即將發出去的那份**，而不是已經發出去的那份。

### 註記
- 無資料庫異動。
- TEST_CHECKLIST 5b 已列入升級關卡。

## [0.6.16] - 2026-09-14

### 修正
- **伺服器產生的訊息會跟著讀的人的語言走了。** 後端產出的錯誤文字（「跳板「X」尚未信任
  主機金鑰」、「403 拒絕存取：帳號群組權限或 address 限制不足」、SFTP 的「找不到
  「/etc/nope」」、IP 上的防火牆命中原因）都是寫死的中文句子，所以英文與日文介面照樣
  顯示中文。這不是日文才有的問題：**英文版上線以來，英文使用者看到的錯誤訊息一直是中文**，
  而且什麼錯都不會報，所以沒有人把它當成 bug 回報。

  後端現在送的是 `{code, params, message}`，句子由瀏覽器用 `errors.<code>` 組出來。約 60 個
  檔案、287 個代碼：所有會出現在畫面上的服務層例外（`RouterOSError`、`CertError`、
  `ESXiError`、`SftpError`、`SSHTunnelError`、`RackPlacementError`、`PveConsoleError`、
  `TransferCryptoError`、各 DNS adapter、FortiGate、Palo Alto、Zabbix…）、SSH/SFTP/RDP/
  VNC/BMC/PVE 主控台的 WebSocket 錯誤框，以及所有會把這些往外轉的端點 `detail`。
  `message` 保留為退路，所以漏補翻譯的代碼會退回成跟以前一模一樣的字。

  這一輪順便挖出兩件事：

  - **Proxmox 的兩階段驗證輸入框早就跳不出來了。** 前端是靠 `detail.code` 決定要不要顯示
    6 位數驗證碼欄位，但攔截器在任何呼叫端看到之前就把 `detail` 攤平成字串了：那個分支
    永遠不會成立。代碼現在另外掛在 `detail_code` 上。
  - **翻譯不可以把證據吃掉。** `detail_of()` 一定把原文掛成 `reason`，每一句退路翻譯都要把
    它插回去（「pfSense 回報錯誤：{reason}」）。少了這一步，翻譯會**移除**唯一能分辨
    「是 DNS 解不出來、還是連線被拒、還是憑證不對」的那部分。

  另外加了守門測試：掃原始碼裡每一個 `code=` / `ui_detail()` / `detail_of()`，三個語系
  少補一個就紅。這種失效是安靜的，非得有測試擋著。

### 變更
- **文件站的截圖改成逐語言，而且取自一份虛構資料。** 網站的英文與日文頁面配的是中文截圖，
  看起來像「這套產品其實只有中文」。現在有 `docs/shots/{zh,en,ja}/`，換語言時跟著換圖。

  圖是用 `scripts/demo_dataset.py` ＋ `scripts/docs-shots.mjs` 產的，所以補拍得出來：資料是
  編的（4 個站台、6 座機櫃、5 個子網路、39 個位址、23 台裝置、一條穿過跳線盤的線路），
  位址全部落在 RFC 5737/RFC 3849 的文件保留網段，畫面裡沒有任何一樣東西屬於真實網路。
  舊的截圖是對著一台實際在跑的系統拍的。

### 修正（測試）
- **一支安靜壞掉的瀏覽器測試。**「IP 頻繁更換 MAC」那支會灌六筆 ARP，而規則看的是
  **最近 7 天**；但 seeder 只在「還不存在」時才建立，所以灌過一次之後時間就再也沒有更新，
  過一個星期 fixture 自己掉出窗外。失敗訊息寫「等不到表格列」，看起來就是功能壞了。
  現在 seeder 每次都重新錨定時間，而且那支測試改成**先問後端有沒有樣本**再等，
  沒有樣本的環境是 skip，不是花 60 秒逾時。
- 掃描代理那支用一次性的 `allInnerTexts()` 讀下拉選項，會跟面板掛載賽跑；代理累積多了
  就開始輸。改成會自動重試的 expect。

### 註記
- 無資料庫異動。
- TEST_CHECKLIST 新增 5g（伺服器寫在畫面上的訊息）。
- AI 對話的四張截圖與瀏覽器主控台那張仍是舊的中文圖：前者需要一個連得上的語言模型，
  後者需要一個實際的 SSH/RDP 目標。
- 刻意沒改的：`config.py` 的啟動期密鑰檢查（只會出現在系統日誌）、`BackgroundTask.error`
  （診斷欄位，內容是任意例外原文，本來就不翻譯）。系統檢查頁與異常偵測的說明文字是另一
  整片中文介面，不屬於錯誤訊息，維持原樣。

## [0.6.15] - 2026-09-14

### 修正
- **AI 現在會用使用者實際在用的語言回答。** 五個會把文字送給語言模型的地方，只有兩個
  真的跟著介面語言走。調查視窗用 `lang.startswith("zh")` 判斷，日文使用者會拿到英文；
  未授權 IP 的 AI 判讀卡與防火牆規則異動的解讀，語言指示直接寫在中文提示詞裡，
  所以**英文使用者也拿到中文**。後面這條比日文早就存在，而且沒有人發現，因為它
  不會報錯：答案只是語言不對。

  現在只有一個 `answer_language()`，五個進入點共用，新功能不會自己發明一套規則，
  之後加語言也只要改一處。有測試釘住「五個都要呼叫它」，因為這種失敗是無聲的。

### 變更
- **文件網站的語言切換改成下拉選單，不再是三顆並排的按鈕。** 並排在窄視窗會把頂列
  擠開，而且每多一種語言就更擠；下拉的寬度不會隨語言數量改變。

### 新增
- 資料模型與 phpIPAM API 對照表的日文版。

### 說明
- 沒有資料庫變更。
- `DATA_MODEL` 有兩處在 0.6.14 之後就過時了，一併更正：`user_preferences.locale` 補上
  `ja-JP`（並註明加語言時 CHECK 約束要靠 migration 一起放寬，否則存檔會失敗而畫面上
  只寫「儲存失敗」），以及兩個 Wazuh CVE 計數欄位已移除。

## [0.6.14] - 2026-09-14

### 新增
- **日文成為正式的第三語言。** App 介面（全部 3,491 條字串）、整個文件網站，以及主要的
  Markdown 手冊（README、INSTALL、SECURITY、PLUGINS、UPGRADE_FROM_0.4）都有了日文版，
  與繁體中文、英文並列。選擇語言是一般的偏好設定，跟著帳號存、跨裝置一致；naive-ui
  自己的字串（日期選擇器、分頁、上傳）也會跟著換，畫面不會一半一半。

  加一種語言不只是多一個字串檔，而下面每一件事**漏掉都不會報錯**：某個語系少一個鍵，
  vue-i18n 會安靜地退回英文，畫面只是「有些地方是英文」；而 `user_preferences.locale`
  有 CHECK 約束，沒有 migration `0139` 的話，使用者選了日文就會存檔失敗，畫面上只寫
  「儲存失敗」。這兩件事現在都由測試釘住：`check-i18n` 要求三個語系的鍵集合完全一致、
  一支 vitest 確認日文檔裡沒有沒翻到的中文且插值參數一個不漏、一支 e2e 在真的瀏覽器裡
  切語言並走過主要頁面，找有沒有原始的 i18n 鍵被印在畫面上。

- **安裝/升級的疑難排解頁**：
  [troubleshooting.html](https://jasoncheng7115.github.io/jt-ipam/troubleshooting.html)，
  可搜尋的 Q&A，附可點選的目錄，三種語言都有。`install.sh` 或 `jt-ipam.sh` 失敗時會印出
  這個網址，而且**跟著操作者終端機的語言**走（`LANG=ja_JP` 連日文頁、`zh_*` 連中文頁，
  其餘連英文）。在這之前，安裝失敗就停在一行 `FATAL:`，下一步無處可去。

### 安全性
- **vitest 與 @vitest/coverage-v8 升到 4.1.11**（GHSA-82fw-gwwq-j7x9，路徑穿越，moderate）。
  這兩筆是 Dependabot 找到的，不是我們：我們自己的稽核門檻設在 `high`，所以 CI 一路都是綠的。
  門檻已改成 `moderate`：把門檻設在看不到問題的高度，等於沒有掃。
- 工具頁的範例位址改用 RFC 5737 的文件用網段，不再用 RFC 1918 的私網位址，ZAP 掃描不會再
  對它們報「私有 IP 洩漏」。報告裡混著必然出現的告警，真正該看的那一筆就會被淹掉。

### 移除
- **Wazuh 的兩個 CVE 數量欄位**，它們從加進來的那天起就沒有任何程式在寫（migration `0138`）。
  Wazuh 4.8 起 manager API 沒有漏洞端點，唯一來源是 Wazuh Indexer，接上去要一組能讀整個
  SIEM 的憑證。所以 API 與 MCP 工具一直在回一個永遠是 null 的 `cve_critical`：那讀起來像
  「查過了，沒有漏洞」，而不是「從來沒查過」，比不回傳更糟。舊的匯出檔仍然匯得進來：
  不認得的欄位會被忽略。

### 修正
- 機櫃圖與很長的 API 路徑不會再把文件頁面在手機上撐出橫向捲動（格線欄位的預設最小寬度是
  `auto`，一行長字串就能把整頁撐開）。

### 說明
- migration `0138` 與 `0139`。`0139` 從系統目錄查出 CHECK 約束的名字再刪掉重建，而不是把名字
  寫死：那個名字在不同環境裡不一樣，寫死一定會有一邊壞掉。

## [0.6.13] - 2026-09-13

### 修正
- **升級卡在「歷史對不上」時會自己復原。** 升級用的是 `git pull --ff-only`，而腳本跑在
  `set -e` 底下，pull 一失敗，整個升級就停在那裡：**沒有備份、沒有 migration、沒有建置、
  也沒有重啟**，而操作者只看到 git 自己的錯誤訊息。更糟的是它不是偶發：之後每一次升級
  都會用同樣的方式失敗，因為儲存庫的狀態沒有變。解法是 `git reset --hard origin/<分支>`，
  而那是沒有人猜得到的。

  實務上會走到這裡的原因有幾種：有人直接在機器上 commit 過、clone 不完整、
  或上游改寫過歷史。這些情況下，簽出的原始碼本來就只是上游的副本
  （客戶自己的設定在 `/etc/jt-ipam`，不在儲存庫裡），所以重設到遠端是對的動作。
  **不會靜靜丟掉東西**：只存在於本機的 commit 會被留在一個帶時間戳的分支上，訊息也會講明放哪。

### 變更
- **安裝/升級腳本自己的測試接進 CI 了。** `scripts/tests/` 底下的守門測試原本
  沒有被任何 CI 跑到：沒有人跑的守門等於沒有。本機 `scripts/ci.sh` 與 GitHub Actions
  都會跑，並新增一支覆蓋上面那條復原邏輯（用兩個暫時的儲存庫模擬上游改寫歷史）。

### 說明
- 沒有資料庫變更；這一版只動安裝/升級腳本與測試。

## [0.6.12] - 2026-09-08

### 新增
- **異常偵測可以排程執行**（管理 → 異常偵測 → 排程）。偵測邏輯早就寫好了，但一直只能靠人
  按「執行偵測」：IP 衝突、非法 DHCP 伺服器、對外曝險不會挑上班時間發生，沒有排程就等於
  「有人記得去按」才會發現。

  頻率有四種：**每隔 N 分鐘**（下限 5 分鐘）、每天、每週的指定幾天、每月的指定某一天。
  營運性質的偵測用得上分鐘等級：那和 AI 巡檢那種「一天一次、要打 LLM」的工作不同，
  所以間隔模式只給這裡，巡檢仍然只用固定時刻（間隔式排程會跟著執行時間往後漂）。
  下限 5 分鐘不是隨便訂的：排程是由 `jt-ipam-sync.timer`（約 5 分鐘一輪）觸發，
  設得更密不會更即時，只會讓人以為設定沒生效。

- **排程執行只通知「與上次相比是新的」發現。** 這是排程能不能用的關鍵：偵測結果是
  **目前的狀態**不是事件流，同一個沒處理的 IP 衝突每次跑都會再出現一次。若照原本的作法
  每輪都通知，開兩天之後整類通知就會被使用者當雜訊關掉：真正的新事件也一起被忽略。
  比對用的是穩定欄位（IP/MAC/網段/裝置名…）組成的指紋，不是整包 JSON 雜湊：
  「最後出現時間」這種每次都會變的欄位若納入比對，去重等於沒做。
  手動按「執行偵測」的行為不變（結果就在眼前，本來就不靠通知）。

### 變更
- 排程時刻的判斷（每天/每週某幾天/每月某一天，含把 31 號夾到短月最後一天）從
  `services/ai_audit.py` 抽成共用的 `services/schedule.py`。同一段邏輯留兩份實作的下場，
  是之後只有一份會被修到，而這種差異在畫面上完全看不出來。

### 新增（續）
- **異常偵測的通知可以逐類別決定**（管理 → 通知發送設定）。原本整個異常偵測只有一列
  `anomaly.detected`：十種發現要嘛全通知、要嘛全不通知。但它們的份量差很多：
  「非法 DHCP 伺服器」要立刻處理，「失聯 IP」比較像每週整理一次的清單。混在一起的結果是
  使用者為了不被吵而整類關掉，真正要緊的那幾種也一起消失。
  **升級不會改變既有行為**：已經把異常通知的 Email 打開的站台，十一類升級後都還是開著
  （舊的那一列仍是預設來源，第一次儲存後改以逐類別為準）。

- **新的異常規則：一個 IP 頻繁更換 MAC。** 既有的「MAC 變動」問的是「同一個 MAC 出現在
  兩個交換器埠」（接錯線/偽裝）；這一條是反過來：同一個 IP 一直換 MAC，可能是 DHCP 集區被反覆
  重用、有人手動搶用固定 IP，或那台機器開了位址隨機化。發現裡會列出每個 MAC 的時間，
  並標示哪些是**本地管理位址**（隱私隨機化的特徵）。

- **逐 IP 的異常忽略**（migration `0137`）。Windows 11/macOS/iOS/Android 開了隱私隨機化
  之後每次連線都換 MAC：沒有忽略機制，使用者只能把整條規則關掉，連真正的 IP 搶用也一起
  看不到。忽略是**逐類別**的（標了「這台會自己換 MAC」不代表它失聯也不用報），而且**不是所有
  類別都能忽略**：像「非法 DHCP 伺服器」「IP 衝突」不該讓人用「這台就是這樣」關掉。
  刻意**不自動**跳過隨機化位址：那也可能是有人在做 MAC 偽裝，程式只把事實講出來，判斷留給人。

- **MAC 變更會出現在 IP 的異動記錄裡了。** 主機名稱每次改變都會寫一筆，MAC 卻不會：
  於是 IP 詳細資料頁的時間軸看得到「主機名稱變更」，卻永遠看不到「這台什麼時候換了網卡」，
  即使 ARP 表裡看得出來。

### 修正（續）
- **FDB 的「歷史」與「目前有效」混在一起用**（外部 review 指出，查證屬實）。
  推導 IP 的交換器位置時讀的是**全部**歷史 FDB，只過濾「有埠名」：半年前只出現過一次的埠，
  和今天的埠有同等發言權，於是 `switch_port` 可能指向一個早就搬走的位置，而畫面上完全正常。
  現在只採用近期仍被看到的條目（`FDB_CURRENT_MAX_AGE_HOURS`，預設 24 小時）；歷史照樣留著。
- **不再把 LibreNMS 的時間戳丟掉。** 同步時 `first_seen_at` / `last_seen_at` 一律蓋成 jt-ipam
  的同步時間，而 LibreNMS 自己就記了 `created_at` / `updated_at`（實機驗到某筆是 2021 年首見、
  當天才更新）。丟掉等於把「這個 MAC 在這個埠待了幾年」變成「今天才第一次看到」。
- **FDB 現在會過期回收**（`FDB_RETENTION_DAYS`，預設 365 天，0＝永久）。ARP 早有回收、FDB 沒有，
  只會無限累積。保留期給得長是刻意的：這張表的價值就是「那台機器以前接在哪個埠」。

### 新增（通知）
- **八類新的告警接進通知**，全部可在 管理 → 通知發送設定逐項開關：

  | 事件 | 為什麼值得吵人 |
  |---|---|
  | `integration.sync_failed` | token 過期、API 金鑰換掉 → 同步停掉好幾天，IPAM 顯示的還是舊資料，畫面上一切正常 |
  | `agent.offline` | 掃描/憑證代理失聯。前者沒回報＝沒有存活資料；後者＝憑證換了沒人來拿 |
  | `system.health` | 系統診斷的 **bad** 項目（磁碟、資料庫結構落後、背景作業停擺）|
  | `dhcp.pool_exhausted` | 集區用完的當下，新機器直接拿不到位址，而現場症狀是「網路壞了」 |
  | `jump_host.key_changed` | 指紋改變是中間人攻擊的訊號。原本只有在有人開主控台時才擋得下來 |
  | `cert.fetch_failed` | 抓不到新版憑證沒有任何症狀，直到到期那天 |
  | `audit.chain_broken` | 原本會發但**設定頁上關不掉** |
  | `ip.stale` | 同上 |

  **狀態類的只在「開始」與「恢復」時發**（`services/state_alert`）。這是它們不變成噪音的
  前提：整合每 5 分鐘同步一次，token 過期的那台每輪都失敗，逐輪通知一天就是 288 則，
  使用者第二天就會把整類關掉，然後真正的新問題也一起消失。整合另外要**連續失敗兩輪**
  才算壞掉（偶發逾時不吵人）。

  代理的失聯門檻**逐類型不同**：掃描代理是常駐長輪詢（預設 300 秒一輪），30 分鐘沒回報
  就不對勁；憑證代理是 systemd timer，安裝腳本的預設是 **daily**，所以給兩天，
  漏掉一次每日執行可能只是重開機，連續兩次沒來才是真的。這個數字是在實機上驗出來的：
  用同一個 30 分鐘門檻時，17 台憑證代理在同一輪全部被誤報。

  幾個刻意的判斷：**從沒回報過**的代理不算失聯（那是剛建好還沒裝上去）；**連不到**跳板
  不算金鑰改變（報成中間人攻擊會讓人不再相信這則告警）；系統診斷的 **warn 不發**
  （診斷頁長期有一半是 warn，那些不是「出事了」）；某項檢查**整個消失**時不宣稱
  「已恢復」，因為我們只是不知道了。

  **子網路使用率刻意不做成通知**：那是規劃用的數字，慢慢逼近門檻是常態，做成通知只會
  變成每天一則「還是很滿」。

### 說明
- 預設關閉。排程會發通知給所有管理員，升級不該讓任何站台突然開始發信。
- 沒有新的 migration；設定存在既有的 `system_settings`。
- ⚠️ **升級要一併更新 `scripts/jt-ipam-sync.py`**（排程的觸發點在那裡）；
  走 `jt-ipam.sh upgrade` 的站台會自動涵蓋。

## [0.6.11] - 2026-09-07

### 修正
- **區段清單少掉一半的區段**（GitHub issue #27）。回報者有 95 個區段，畫面只顯示 50 個；
  把每頁筆數改成 500 也沒用，而且下方還寫著「共 50 筆」：**連總數都是錯的**。

  原因是這一頁只向後端要了第一頁 50 筆，而分頁與搜尋都是前端在做：資料沒到齊，
  前端就分不出「這是全部」還是「這是第一頁」。那個「共 N 筆」數的是載進來的列數，
  所以它會理直氣壯地告訴你總共只有 50 個。現在逐頁抓到完才交給表格。
  **子網路頁是同一個形狀**（單頁 500 筆），一併修掉：超過 500 個子網路的站台
  原本會安靜地少掉後面全部。

- **裝置的「主要 IP」選不到、打關鍵字也找不到**（同一則 issue）。下拉一次載 500 筆位址，
  然後在**已經載入的那 500 筆裡**做前端過濾。站台一旦超過 500 個位址，剛建好的那筆
  就不在清單裡，而關鍵字搜的是記憶體、不是資料庫，所以怎麼打都找不到。

  搜尋改送到後端。抽成共用的 `useIpOptions`，裝置清單頁的表單、裝置詳細資料頁的
  編輯視窗、以及「連結 IP」對話框三處共用同一份實作：這三處原本各有一份，
  修一處不會讓另外兩處變好。編輯既有裝置時會補抓目前選中的那筆，否則它若不在
  第一批結果裡，下拉會顯示空白（看起來像資料掉了）。

### 說明
- 沒有資料庫或 API 變更；`/addresses` 的 `q` 參數本來就在，只是前端沒有用它。
- 測試清單補上兩條：跑瀏覽器測試前要先灌樣本資料，以及**清單頁不能只靠「打開來看」驗**，
  要拿畫面宣稱的總數與伺服器對帳，而且資料量要大於一頁。

## [0.6.10] - 2026-09-05

### 新增
- **版本資訊頁會講出授權條款。** 這是 AGPL 專案：散佈與修改的義務跟著授權走，
  使用者不該為了知道自己在用什麼授權而跑去翻原始碼。字串由後端提供（安裝後讀套件
  metadata，那份由 `pyproject.toml` 產生），旁邊附上授權全文的連結。

  授權**改過一次**（2026-08-15 從 Apache-2.0 改為 AGPL-3.0-or-later），而宣告散在四個
  地方：`backend/pyproject.toml`、`frontend/package.json`、根目錄 `LICENSE` 全文，以及
  現在畫面上這一行。少改一處，畫面就會理直氣壯地顯示錯的授權：那比不顯示更糟。
  所以四處由 `tests/test_license_declaration.py` 綁在一起，任一處沒跟上就會紅。

### 修正
- **LLM 設定頁一開就四個 500。** `GET /system/llm/models` 只處理了「連不上」
  （`httpx.HTTPError`），沒處理「**被我們自己的連外防護擋下**」，
  而預設的 Ollama 位址正是 `http://127.0.0.1:11434`，loopback 在 `safe_http` 是一律封鎖的
  （要放行得自己設 `OUTBOUND_ALLOW_CIDRS`）。畫面上只有「伺服器發生錯誤」，
  看不出被擋的是哪個位址、更看不出怎麼放行。

  被自己的防護擋下**是預期內的結果，不是伺服器故障**：現在回 200 加一則講得出
  下一步的訊息（哪個位址被擋、要在哪個設定加什麼）。同一類錯誤在 AI 對話那條路徑
  早就有接，這是單點遺漏。

### 說明
- 沒有新的 migration；資料庫結構不變（仍是 `0136`）。安裝/升級不需改：沒有新的
  Python 或 apt 套件、沒有新的 systemd unit、沒有新的對外監聽埠。

## [0.6.9] - 2026-09-05

### 新增
- **系統診斷頁（管理 → 系統診斷）。** 按一個鈕、在畫面上看結果、可下載純文字記錄檔貼進工單。
  內容包含資料庫結構版本、PostgreSQL 與擴充、前端建置是否與後端相符、背景作業、整合的最後錯誤、
  磁碟空間、ICMP 能力，以及**資料健檢**：每一項都附「怎麼修」，而不是只說「有問題」。

  它的由來是一則客戶回報：儀表板數得出 55 台裝置，裝置清單卻是 Internal Server Error 加一片空白。
  過程中我們請客戶做的每一件事（「到伺服器跑這個」、「貼這段 SQL」）都是**我們自己該做的診斷**。
  系統層的檢查（systemd、nginx、備份檔、掃描代理）後端仍然看不到，頁面上會明講，
  不會讓人以為「這裡全綠就等於一切正常」。

- **啟動時就會偵測資料庫結構落後**，寫進錯誤日誌，並在畫面上以紅色橫幅告知管理員。
  升級中斷造成資料庫沒跟上時，讀取完整資料的頁面會 500、只顯示數量的頁面卻正常。
  系統開機時就知道這件事，卻一直沒有講。

### 修正
- **AI 巡檢按了忽略之後，不會再跳回來。** 使用者回報「忽略了又出現，只好一直按忽略」。
  指紋原本是「分類＋引用到的位址集合」，但模型每一輪引用的是**不同的子集**：
  實機上同一件「IPMI 在服務網段」已經變成五筆，分別引用 `{.60}`、`{.46}`、`{.60,.46}`、
  `{.74,.60,.54}`，還有一筆是模型把位址打錯的。現在忽略記在**對象**上：一條發現講的位址
  全都被忽略過就不再開啟；**牽涉到新的位址時仍然會出現**，那是新資訊，不是重複。

- **一列資料不再讓整個清單頁掛掉。** `DeviceRead` 繼承了寫入端的限制（vendor/model ≤ 64 字、
  u_position 1–99），但資料庫裡這些欄位是 `text` 與無約束的 `integer`，整合同步進來的值本來就
  可能更長或超出範圍。一列不合規就讓整個裝置清單回 500，而且完全看不出是哪一筆。
  讀取用的 schema 現在接受資料庫容得下的內容；寫入端的限制留在它該在的地方：輸入時。

## [0.6.8] - 2026-09-05

### 新增
- **主控台可以經由跳板主機連線（GitHub issue #24 階段一，Beta）。** 後端連不到的站台，可以在
  前面擺一台 SSH 跳板：後端 → 跳板 → 目標。出口設在子網路上，個別 IP 可以覆寫，
  解析順序是 **IP ＞ 子網路 ＞ 直連**。

  這個功能要解決的歧義，其實早就被結構解決了：主控台一律是從**一筆 IP 記錄**啟動的，
  而每筆 IP 必然屬於唯一一個子網路。所以多個客戶共用同一段私網位址不會互相混淆，
  不需要另做消歧機制。

  **要防的失敗不是「連不上」，是「連到別人」。** 需要跳板的站台正是私網網段重疊的站台，
  所以主控台若安靜地退回直連，就會連到**另一個客戶**的機器，而畫面上不會有任何訊息。因此：
  - **主機金鑰沒釘選就不允許連線。** 「測試連線」會取回指紋但**不送帳密**；人核對並信任之後，
    跳板才會真的被使用。指紋改變時會中止並警告可能遭中間人攔截。
  - **BMC 是擋下來，不是退回直連。** IPMI/SOL 走 UDP 623，而 SSH 通道只能轉發 TCP，
    所以指派了跳板的位址開 BMC 主控台會回一個講明原因的錯誤。noVNC 不受影響：
    它連的是 Proxmox 整合設定的虛擬化主機，不是這筆 IP 的位址。
  - 刪除跳板時會告知有多少子網路與位址會因此回到直連。
  - 每一條 session 都會記錄經由哪台跳板：稽核記錄裡有，畫面上也看得到。

  連到同一台跳板的多個 session **共用一條 SSH 連線**，並有逐跳板的同時連線上限；
  轉發與 WebSocket session 同生共死。

  支援 SSH、SFTP、RDP、VNC。已用**真的 SSH 跳板**在真實瀏覽器驗過：SSH shell 與 SFTP 目錄清單
  都走完整兩跳路徑，另外驗了連線共用、同時連線上限，以及轉發失敗後有沒有把計數還回去。

  一個值得記下來的細節：aardwolf 的 `create_connection_newtarget()` 只換 RDP/VNC 目標的
  ip/hostname，**連接埠沿用 URL 解析出來的那個**。如果沒把埠寫進 URL，走跳板的 RDP 會連到
  `127.0.0.1:3389`，也就是後端主機自己。

### 說明
- Migration `0136` 新增 `jump_hosts`，並在 `subnets` 與 `ip_addresses` 各加一個可為空的
  `jump_host_id`。
- 安裝/升級不需改：沒有新的 Python 或 apt 套件、沒有新的 systemd unit、沒有新的對外監聽埠。
  後端要連得到跳板的 SSH 埠。
- **階段二（經掃描代理反向中繼，給只能由內往外撥回的站台）不在這一版**；那才是原 issue 的情境，
  仍然未實作。

## [0.6.7] - 2026-09-04

### 修正
- **頁面動作放回工具列，不放卡片標題區。** 0.6.5 為了不讓「匯出/重新整理」（以及 IP 異動記錄
  的說明文字）自己佔一整列，把它們移到卡片標題列，但標題列不是它們該待的地方。現在改成接在
  篩選列後面依序排下去，並把兩顆按鈕綁成同一個 flex 子項，換行時一起換，不會出現「重新整理留在
  上一行、匯出自己掉到下一行」的破碎排法。說明文字則獨立成篩選上方的一行。
  兩頁都在 1440 / 1100 / 900 三種寬度看過，並斷言沒有橫向溢出。

## [0.6.6] - 2026-09-04

### 修正
- **後端套件的版本號不會再過期。** `backend/pyproject.toml` 寫死 `version = "0.3.0"`，
  產品都走到 0.6.x 了還留在那裡：發版流程會改 `app/version.py`、`package.json` 與兩份 README，
  多出第五個要「另外記得」的地方，就是遲早會與事實不符的地方。現在改成從 `app/version.py`
  取（`[tool.hatch.version]`），並用實際建出 wheel、以及跑安裝腳本用的那道
  `pip install -e .` 驗過。
- 還有兩處把產品描述成「新世代 IPAM」，這個講法其他地方早就換掉了。
  FastAPI 的應用描述（會出現在 API 文件頁）已與全站一致。

## [0.6.5] - 2026-09-04

### 變更
- **IP 異動記錄可以依區段/子網路/單位篩選。** 這一頁裝的是全站所有位址的變更，但實務上帶著
  問題來的人要問的是「**這個單位**這週有什麼變動」或「**這個網段**有什麼變動」。單位篩選沿用
  全站一致的繼承規則：子網路自己沒設單位時，用所屬區段的。只比對 `subnets.customer_id` 會把
  「只在區段層指定單位」的站台整批安靜漏掉：少幾列，畫面上不會有任何訊息告訴你少了。
- **RIPE / TWNIC 匯入從「管理」移到「進階」。** 它是查詢與匯入的工具，不是系統設定。
  `/import` 這條路由保留，舊連結不會壞；兩個分頁抽成共用元件，頁面與選單入口不會各自走鐘。
- **頁面動作不再自己佔一整列。** 拓樸圖的「匯出/重新整理」原本靠右獨占一列，白白多一條空帶，
  視窗一窄又會跟篩選列擠在一起；現在移到卡片標題列、與標題並排。IP 異動記錄也一併比照：
  這版多了三個篩選，不改的話「匯出」會被擠到第二列自己一個。

## [0.6.4] - 2026-09-04

### 修正
- **FortiGate：沒有分割 VDOM 的機器，不再自己猜一個 VDOM 名稱**（GitHub issue #26，
  使用者問「工具是否只支援有分割 VDOM 的 FortiGate」）。看過程式後確認 VDOM 從來不是必要條件，
  但當 VDOM 清單讀不到時（權限不足，或該韌體沒有那支端點），整合會退回字面上的 `root`，
  並把它**帶進每一支請求**。沒開 VDOM 的機器上 `root` 通常是對的，但那是巧合不是保證：
  一旦某個韌體版本對「VDOM 關閉時仍帶 vdom 參數」有意見，**所有端點會同時失敗**，
  而現場看到的只是一整排一模一樣的錯誤，完全看不出共同原因是我們自己多送的那個參數。

  現在改成直接問裝置（`system/global` 的 `vdom-mode`）：回 `no-vdom`、或問不到答案時，
  **一支請求都不帶 vdom 參數**，FortiOS 會自己用管理 VDOM，那正是我們要的。
  會被寫進資料的位置（VPN 通道名稱、NAT external id、唯讀檢視的 VDOM 欄）仍顯示 `root`，
  不會出現空白欄位。

- **連線診斷現在分得出「VDOM 範圍設錯」與「這台沒有這支端點」。** 帶著 VDOM 失敗時會再試一次
  不帶 VDOM；若不帶就成功，那一列會明講。FortiOS 對這兩種情況回的錯誤訊息長得一模一樣，
  以前從畫面上根本分不出來。診斷另外會顯示裝置回報的 `vdom-mode`，以及這次查詢究竟有沒有指定
  VDOM 範圍。

### 安全性
- `postcss-selector-parser` 鎖到 >= 6.1.3（Dependabot 警示，低風險/CVSS 2.1：AST 遞迴未設限）。
  它是 `eslint-plugin-vue` 與 `@vue/eslint-config-typescript` 的**開發期**間接相依，
  不會進到建置出來的前端，所以這是加固建置環境，不是產品本身。

## [0.6.3] - 2026-09-04

### 新增
- **MikroTik RouterOS 整合（Beta，第一階段）。** 走 RouterOS v7 的 REST API 唯讀拉取
  （裝置需啟用 `www-ssl`，帳號只要 `api` + `read`）。同步 DHCP 租約、DHCP 發放範圍、
  防火牆 filter/mangle/NAT 規則、address-list、VPN（PPP 連線與 WireGuard peer），
  以及**預設關閉**的 ARP 全表。新增管理頁「整合 MikroTik」與唯讀的「路由器 (MikroTik)」檢視；
  規則、address-list、NAT 來源篩選、IP 詳細資料的防火牆反查、規則異動偵測、AI 對話工具、
  稽核目標名稱、系統匯出/匯入、排程同步全部跟上（由 `tests/test_integration_coverage.py` 把關）。

  **這個整合是圍繞著「不可以把路由器拖慢」設計的**。提出需求的站台，MikroTik
  （CCR2004/CCR1072）就是他們的**主力路由器**：
  - 一輪同步共用同一條 TLS 連線，不再每支端點各做一次握手；
  - 區段**嚴格序列執行**，中間插入可調整的間隔，**絕不平行打多支端點**；
  - 每個區段跑完重讀一次 CPU 負載，超過門檻就**停掉本輪剩下的區段**，並把原因記下來、
    在清單上標示出來；
  - 每一支請求都帶 `.proplist`，能在伺服器端過濾的就過濾，讓路由器少序列化東西；
  - 回應有大小上限（RouterOS 的 REST **沒有分頁**），而 `/ip/route` 與連線追蹤是**在程式裡擋掉**，
    不是只寫在註解裡；
  - 重的區段**預設關閉**，而且「測試連線」會回報**每支端點的列數與耗時**：
    要不要開那一段，由看得到數字的人決定。

  兩個限制寫明而不是藏起來：**RouterOS 6.x 沒有 REST API**，遇到時會直接指名版本，
  而不是回一句含糊的連線失敗；以及**我們不宣稱零影響**（任何查詢都會用到路由器的 CPU，
  能保證的只有「頻率低、資料少、忙就讓路」）。

- **`arp:mikrotik` 可以當上線證據，但成立的理由跟其他廠牌不同。**
  RouterOS 的 `/ip/arp` 沒有 age/TTL/到期秒數，所以 OPNsense（`expires`）、FortiOS（`age`）、
  PAN-OS（`ttl`）那套「推回真正被更新的時刻」在這裡用不上。改成**只收 `status=reachable`**：
  那個狀態的定義就是「在可達性逾時之內被確認過」，因此蓋上同步當下的時間站得住。
  `stale`/`delay`/`probe`/`permanent` 等一律不記。DHCP 租約仍歸 `lease:mikrotik`
  （不會過期、預設不採信為上線）。

- **出站 HTTP 多了共用連線與回應大小上限**（`safe_client()`、`max_bytes=`）。
  這兩項是上面那些保護的前置條件，其他整合也可以用。

### 修正
- **防火牆規則異動偵測讀到的是過期的資料庫狀態，其中三家等於完全沒有在運作。**
  正式環境的 session 是 `autoflush=False`，而多數整合的規則同步是「把這台的列整批刪掉、
  再整批寫回」：DELETE 立刻進資料庫，新的列卻還躺在 session 裡。`run_sentinel()` 接著去查
  規則表，讀回來的是**空的**。對鏡像取代的廠牌（FortiGate、Palo Alto，以及這版新增的
  MikroTik）而言，就是每一輪都存下一份空快照：規則異動偵測安靜地什麼也沒做，
  而且任何地方都不會出現錯誤。OPNsense 因為多半是更新既有列而「看起來正常」，
  但這一輪新增的規則要等下一輪才會被看見。現在 `run_sentinel()` 會先 flush 再讀。

  這與 0.5.204 那次稽核鏈斷掉是同一個陷阱，也因為同一個理由躲過測試：測試 fixture 的
  session 是 `autoflush=True`，整個情境在測試裡永遠是綠的。新加的回歸測試會自己把
  `autoflush` 關掉，拿掉修正就會紅。

### 說明
- Migration `0135` 新增 `mikrotik_routers` / `mikrotik_rules` / `mikrotik_address_lists`。
- 安裝/升級不需改：沒有新的 Python 或 apt 套件、沒有新的 systemd unit（沿用
  `jt-ipam-sync.timer`）。後端要連得到 RouterOS 的管理介面（多半在私網），
  因此適用 `OUTBOUND_ALLOW_PRIVATE`。
- FDB（`/interface/bridge/host`）與鄰居探索（`/ip/neighbor`）**刻意不在這一階段**：
  `fdb_entries` 綁的是 LibreNMS 裝置、`librenms_links` 需要 LibreNMS 整合，
  要讓 MikroTik 成為來源得先動結構。半套接上去的話，交換器在拓樸圖上會是「什麼都沒有」。

## [0.6.2] - 2026-09-03

### 新增
- **交換器的埠說明會從 LibreNMS 同步過來了。** 埠的 `ifAlias`（交換器上設的 description，
  現場通常是整頁最有用的一行，例如「人資-陳小姐-10.0.0.5」）本來沒有被抓進來，所以我們的
  連接埠清單說明欄整排都是破折號，旁邊 LibreNMS 卻寫得好好的（使用者回報）。現在同步進
  `device_ports.description`。
  **只是重複介面名稱的 alias 會被忽略**：Linux 主機上 LibreNMS 給的 `ifAlias` 就等於
  `ifName`/`ifDescr`，對實機做過一次唯讀試算是 88 個埠都屬於這種、真描述 0 個，
  照抄只會把說明欄塞滿 `eno1np0`，比空白還糟。LibreNMS 沒有值時不會清掉既有的說明
  （與埠 MAC 同一條規則）。

### 修正（機櫃圖與設定頁版面）
- **視窗窄的時候，證據來源的選項會衝出卡片外。** 選項格線是 flex 子項，而 flex 子項預設縮不到比
  內容更小，820px 時整片超出卡片 195px。連同**測試的漏洞一起補**：版面測試改成逐一走五種寬度，
  全路由巡檢也改在 900px 跑並斷言每一頁都不可以橫向捲動。只在寬螢幕跑的版面測試，對「窄了才會
  出現」的缺陷等於沒測。
- **「整合 Proxmox VE」有時點進去下面是空的**，要再點一次分頁才出現：作用中的分頁是在
  `onMounted` 才設定的，第一次渲染時指向一個在管理模式下不存在的分頁。改成在 setup 就決定，
  並加上跟著路由走的 watch：兩個選單項共用同一個元件，互相切換時不會重新掛載。
- **PVE 防火牆分頁沒有叢集欄位**，更嚴重的是規則只用 VMID 配對。VMID 只在單一叢集內唯一，
  有兩座叢集時一台 guest 會吃到另一座的規則：規則數與展開內容都是錯的。
  現在以（叢集, VMID）配對，並顯示叢集。
- **機櫃圖的裝置名稱不理會對齊設定。** 選了「置中」還是靠左。名稱框是絕對定位、要橫跨整台裝置的
  高度，卻同時帶著給文字用的 `max-width: 110px`：`left` 與 `right` 都釘住又限寬時，瀏覽器會保留
  `left`、丟掉 `right`，於是一個 126px 的框貼在左邊，文字在**那個框裡**置中。這是量出來的，不是看的
  （框寬 126、整列寬 250）。
- **跨多 U 的名稱會被下面幾格蓋掉。** 名稱本來就要溢出自己那一格，但下面幾格是後面才畫的：
  2U 被切一半、4U 整個不見。兩者都補上量幾何的測試。
- **並排的欄位上下沒對齊。** 先前那條「相鄰欄位補上邊距」的規則，把同一列右邊那欄往下推了 14px
  （「顯示與地圖」與 GeoIP 兩處都看得到）。間距改由容器負責，不再用兄弟邊距。
- **游標移到裝置上，名稱就不見了。** 點亮用的是 `filter: brightness()`，而套了 filter 的元素會
  變成獨立的堆疊環境：名稱定位在裝置最上面那一格、往下延伸，於是再也疊不到下面幾格之上。
  點亮（以及用 `opacity` 的變暗狀態）改成疊一層半透明色，測試也直接斷言被點亮的格子
  不可以建立堆疊環境。
- **只有一個欄位的卡片仍佔半格寬**，右半邊空著、說明文字卻提早換行。
- 上線判定裡「不會過期」的警語從灰色說明中拉出來，變成獨立的醒目一行。

## [0.6.1] - 2026-09-03

版本號自此進入 0.6.x；0.5.247 是最後一個 0.5 版。

### 修正
- **已關機的主機可能顯示上線超過設定的門檻。** ARP 條目在防火牆表裡會留到逾時為止
  （FreeBSD 是 20 分鐘），而那段期間每一輪同步都把它記成「剛剛看到」，等於把門檻疊在
  ARP 逾時上面。現在每一輪都用條目自己的倒數推回**同一個**觀測時間，所以 12:00 停止回應的
  主機是在一個門檻之後判離線，而不是一個門檻再加二十分鐘。已用測試釘住：模擬關機後連續幾輪
  同步觀測時間不會往前漂，以及「最後看到是 25 分鐘前」在 30 分鐘門檻下上線、20 分鐘門檻下離線。

- **Zabbix 登記成上線判定的來源，卻從來沒有真的餵進去。** 它的同步把主機對應到 IP、也把可用性
  鏡像進自己的表，但**沒有寫回 IP**：判定拿不到、設定頁也列不出來，看起來就像「不支援 Zabbix」。
  現在只有在 **Zabbix 說這台 up** 時才把時間記到 IP 上（`last_seen_zabbix`，migration 0134）：
  `down` 是「不活著」的證據、`unknown` 是沒有證據，寫進去都會變成「看到過」。
  另加守門測試：契約標成會過期的來源，一定要真的接進上線判定。

### 變更
- 上線判定的證據勾選在各分類之間加上分隔線並拉開間距，探測/ARP 表/VPN 連線/DHCP 租約不再擠成一塊；
  欄位標題改為「採計的證據來源」。

## [0.5.247] - 2026-09-02

### 修正（新整合要跟上的每一處）
加入 Palo Alto 時做了同步、規則異動偵測與設定頁，但盤點之後還有一串地方停在前一家。
它們的共同點是**不會壞、只會少**：功能看起來正常，只是少了一家，所以沒人發現。
- **AI 對話看不到它**：`list_firewalls` 只回三家，模型會拿不完整的清單回答「我們有哪些防火牆」；
  也沒有 Palo Alto 的政策/位址物件工具。兩支補上，權限與其他防火牆工具一樣收在全域讀取。
- **IP 詳細資料**的防火牆反查沒有 Palo Alto 的規則。顯示時 App-ID 與服務並列：
  那才是 PAN-OS 規則真正在管的東西。
- **稽核記錄**顯示截斷的 UUID 而不是整合名稱，點下去也沒有去處。
- **未授權 DHCP 偵測**不認得這台防火牆自己的管理位址，它可能把自己報成未授權伺服器。
- **OS 指紋**沒有把 PAN-OS 歸到網路設備。
- **規則異動頁**的說明還寫著「三家防火牆」；異動類型也擠在異動內容欄裡。
  改成獨立欄位，每一列就對齊了。
- **來源優先序頁**對沒有顯示名稱的來源直接印出小寫的鍵（`paloalto`、`zabbix`），
  說明文字也還在列舉一份過時的來源清單。
- **上線判定的證據勾選**長短不一、每列參差。改成依種類分組（探測/ARP 表/VPN 連線/
  DHCP 租約）並用固定欄寬的網格對齊。
- 文件：功能地圖、首頁與 API 端點表都補上 Palo Alto。

### 修正（防火牆的 ARP 表憑什麼算數）
- **防火牆的 ARP 條目被蓋上同步當下的時間，而不是它真正被更新的時間。** 使用者問「ARP 不能當
  上線判定，那 pfSense/OPNsense 的 ARP 呢」，追下去反而先照出我們自己的毛病。兩台 OPNsense
  的實機資料：每一筆都帶 `expires`，從 FreeBSD 的 1200 秒 `max_age` 往下數；84 筆裡有 22 筆
  其實是五分鐘以前更新的，其中 6 筆已經 15～20 分鐘，而我們全部記成「剛剛才看到」。
  那正是我們批評 LibreNMS ARP 的同一件事。現在改用條目自己的時間：`expires`（OPNsense/
  pfSense）、`age`（FortiOS）、`ttl`（PAN-OS）都換算回真正被更新的時刻；永久項目與已標記
  過期的條目跳過；`max_age` 取整批的最大值，站台調過也對得上。廠牌沒給這個欄位時才退回同步
  當下時間，那時它只宣稱「還在 ARP 逾時之內」：刻意用比較弱的說法。
  **判準因此寫清楚了：一個來源能不能宣稱上線，看的是它給不給得出「什麼時候」，不是它叫不叫 ARP。**

### 測試
- **新增「新整合有沒有跟上」的守門測試**（`test_integration_coverage.py`）：逐家比對每一個
  會列舉廠牌的地方（AI 工具、規則異動偵測與它的畫面文案、IP 詳細資料反查、NAT、稽核名稱、
  排程同步、匯出/匯入、證據契約，以及兩種語系的顯示名稱）。裡面也把**刻意只做部分廠牌**的
  兩個功能（對外開放服務、規則劣化偵測）連同理由寫下來，免得下次被當成漏掉「順手補齊」：
  FortiGate 的政策或 PAN-OS 的 App-ID 規則，並不等於「這個連接埠從外面連得到」。

## [0.5.246] - 2026-09-02

### 修正
- **不設密碼的 VNC 永遠連不上。** RFB 3.7 以後，客戶端必須回一個位元組說明自己選了哪個安全型別；
  我們用的函式庫只在「有密碼」那條路徑送，型別 1（None）的分支是空的：於是雙方互等到逾時。
  操作者看到的只有「連線逾時」，指向網路而不是交握。修正與既有的滑鼠修正放在同一處。
- **主控台的錯誤不再把原因藏起來。** 原本所有失敗都回同一句「連線/認證失敗（密碼錯誤或 VNC 設定）」，
  包括最常見的那一種：目標在 RFB 交握前就關掉連線，此時密碼根本還沒送出去。那句話會把人帶去查
  一個從來不是問題的密碼。現在分類（拒絕連線/逾時/交握前被關閉/認證失敗）並帶上底層原文，
  與整合頁同一條規則。RDP 主控台一併套用。

### 測試
- **新增最小 RFB 測試靶**（`frontend/e2e/fixtures/vnc-target.py`，只用標準函式庫），加上一支後端測試
  （對它完成真正的交握）與一支 e2e（在瀏覽器畫出畫面並**量像素**）。在這之前沒有任何測試完成過
  一次 VNC 交握，所以真的連不上某台機器時，我們分不出是自己這半還是對方那半：上面那個
  「不設密碼連不上」的缺陷正是這樣一直沒被看見。

## [0.5.245] - 2026-09-02

### 新增
- **文件站新增 BMC / SOL 設定頁**（`docs/bmc-sol.html`，從功能地圖與 BMC 主控台的設定教學可以點進去）。
  在這之前，關於 BIOS 我們只寫了一句「把 Console Redirection 指到同一個 COM 埠、115200 8N1」，
  而真正決定看不看得到畫面的那幾格完全沒提。新頁把 AMI 的 `Console Redirection Settings`
  畫面重現出來，逐欄給建議值與「設錯會怎樣」，其中最重要的是 **Redirection After BIOS POST**：
  不是 `Always Enable` 的話，轉播會在 POST 結束時停掉，症狀是「看得到 BIOS，開機之後就沒畫面」，
  很容易被誤判成作業系統那邊沒設好。另附「症狀 → 先看哪一格」對照表（空白、亂碼、送幾行就凍住、
  方框字、畫面被切掉），以及 HPE iLO/Dell iDRAC/Supermicro 上對應的設定名稱。

## [0.5.244] - 2026-09-02

### 新增
- **Palo Alto（PAN-OS）整合：Beta。** 獨立的設定頁（不與其他防火牆共用），透過 PAN-OS API
  唯讀同步：ARP 表、DHCP 租約、安全政策（含 App-ID，PAN-OS 規則的語意其實在那裡，不在埠號）、
  NAT 與位址物件，涵蓋所有 vsys。防火牆規則異動偵測一併支援，改了規則會發出與其他廠牌一樣的
  通知與差異。**沒有實機可測**，所以解析刻意容錯，而且「測試連線」會**逐端點**回報讀不讀得到，
  並顯示偵測到的 REST 版本段：PAN-OS 的 `/restapi/v11.1/…` 綁韌體版本，猜錯就整批 404。
- **Wazuh 代理納入上線判定。** 代理的 keep-alive 由 manager 維護、而且會過期，正好符合上線
  證據該有的性質。存的是**代理自己的 keep-alive 時間**，不是我們同步的時間，否則一個三個月前
  就失聯的代理，每次同步都會把那個 IP 標成上線。

### 變更（這一項會改變「上線」的判定，請讀完）
- **防火牆的證據改為逐來源記錄。** OPNsense / pfSense / FortiGate / Palo Alto 同步回來的
  ARP 表、DHCP 租約、VPN 連線，原本**全部**寫進 `last_seen_scanner`。兩個後果：根本沒裝掃描代理
  的站台會顯示「上線 (scanner)」，而且沒辦法只採信其中一部分。現在各自以自己的名字記錄
  （`arp:opnsense`、`vpn:pfsense`、`lease:fortigate`…），上線判定的設定逐項列出，
  而且只列這個站台真的有的整合。
  - 防火牆自己的 ARP 表**可以**宣稱上線：條目以分鐘級逾時淘汰，而且我們每輪重讀。預設維持採信，
    升級後只接防火牆的站台不會整批變離線。**靜態/永久項目會跳過**：那種項目不會淘汰。
  - **DHCP 租約不行**：租期常常比機器的開機時間長好幾天。預設不勾。
  - LibreNMS 的 ARP 一樣不行（沒有改變）：它的 API 根本不回時間。
- 失聯 IP 與「只有 ARP」的偵測跟著同一條規則：防火牆現在還看得到的 IP，既不是失聯、也不算只有 ARP。

### 修正
- **同時使用兩套虛擬化時，儀表板的「虛擬化」節點沒有正確答案。** 那個數字是 Proxmox 與 VMware
  的合計，送去任一頁都只顯示一半，看起來像資料掉了。兩套都有設定時該節點不再跳頁（也不再看起來
  可以點）；只有一套時行為不變。
- **IP 異動記錄會把翻譯鍵直接印在畫面上**（沒有對應翻譯的事件型別，如 `ipChanges.event.update`）。
  改為找不到就顯示原值，與 IP 編輯視窗既有的作法一致。

### 測試
- **每一條路由現在都有測試真的打開過。** 先前的巡檢只走 78 條路由中的 22 條，四十幾個頁面
  從來沒有任何東西打開過。新的測試直接從 router 解析路由清單，新頁面當天就被涵蓋；空白畫面、
  JS 例外、失敗的 API 請求、未翻譯的鍵都會讓它失敗。它一上線就抓到「**新增** Palo Alto 防火牆」
  會 500（API 金鑰加密成錯誤的形狀）：那是所有後端測試都漏掉的缺陷，因為沒有任何一支呼叫過它。

## [0.5.243] - 2026-09-01

### 修正（帳號與權限的全面盤查）
- **登入路徑會把最後一個管理員降權。** 有設定群組對應時，最後一位管理員只要哪天掉出那個
  群組（群組改名、打錯字、目錄異動），下次登入就被降權：從此沒有人進得了管理區，
  只能到伺服器上跑 CLI 救回來。`PATCH` 與 `DELETE` 早就有這道保護，登入沒有；三支外部
  登入（LDAP/OIDC/SAML）現在一致：**永遠不會讓有效的管理員歸零**。
- **刪掉使用者或群組會留下孤兒授權。** `permissions.principal_id` 同時可能指向使用者或
  群組，所以建不了外鍵：沒有人會幫我們清。留下的列在權限頁看得到卻對不到任何人，
  稽核時只能靠猜（**實機資料庫裡已經有一筆**，這次一併清掉）。刪除時會一併清除，
  並把清掉幾筆寫進稽核：那是權限異動，不是刪帳號的附帶效果。
- **刪掉子網路/區段/單位/裝置時，指向它的授權也會清掉**（`object_id` 同樣沒有外鍵）。

### 盤查結果：以下確認沒有問題
使用者/群組的所有端點在 router 層就掛了 `require_admin`；停用的帳號在每次請求與換發
token 時都會被擋；自助改密碼要驗舊密碼；權限指派與群組成員異動都有稽核；
`PATCH`/`DELETE` 的最後一個管理員保護仍在。

## [0.5.242] - 2026-09-01

### 修正
- **LDAP/SSO 帳號的管理員權限開了會自己關掉**（客戶回報）。LDAP、OIDC、SAML 三支登入
  流程都無條件執行 `is_admin = 該使用者是否屬於管理員群組`，而「管理員群組對應」**預設是
  空的**：空清單的判定恆為否，於是每次登入都把管理員關掉，任何外部帳號因此永遠當不了
  管理員，而介面上那個開關看起來明明可以按。
  這是**從「沒有設定」推出「不是管理員」**：沒設定群組對應時，系統對「誰該是管理員」
  一無所知，正確作法是不要動它、把決定權留給本機管理。**有設定時目錄仍然是唯一真相**
  （那正是設定它的用意），而開關旁也直接說明這條規則，因為讓人按了、下次登入又變回去、
  卻不知道為什麼，是最糟的一種行為。

## [0.5.241] - 2026-08-31

### 新增
- **憑證到期通知的天數可以逐張設定**（migration 0131）。不同憑證的更新流程長短差很多：
  手動申請的商業憑證要提前一個月準備，自動續簽的提前七天就夠，同一個門檻套在所有憑證上，
  不是太吵就是太晚。憑證頁每一列多了「到期通知」按鈕，系統設定則有全域預設；
  **未設定＝沿用全域預設，不是不通知**，而且可以從自訂改回沿用（PATCH 的 `null` 是
  「不修改」，所以另外給了明確的旗標，否則設過一次就再也回不去）。

### 修正
- **對外開放服務清單：搜尋某個 IP 卻出現別的 IP。** 表格的 row-key 用了**陣列索引**
  （`key-via-索引`），過濾之後同一個索引指到不同的列，表格就拿舊的列來重用。
  改成在資料建立時給每列一個穩定識別。用 prod 的真實資料重跑同一段過濾驗證過：
  命中 7 筆、全部都是搜尋的那個 IP，與畫面上的「共 7 筆」一致。
- **裝置頁的「虛擬化」卡片沒有中文**：欄位名稱與 `running`/`stopped` 這類狀態都補了翻譯；
  對不上的狀態原樣顯示，硬翻不認得的字只會變成假資訊。

## [0.5.240] - 2026-08-31

### 修正
- **主控台只能用已存的帳密，沒辦法改用別組。** 清空的方式是下拉右邊那個**只有 hover 才
  出現的 ✕**：打開下拉只看到已存的那一筆，自然會以為沒有別的路。可發現性不是「做得到」
  就算數。六個主控台（SSH / SFTP / RDP / VNC / noVNC / BMC）的下拉裡現在都有
  「使用其他帳密（手動輸入）」，選了就回到手動欄位。加了測試同時盯著六個：
  同一種互動只改一個，等於留下五個不一致的地方。
- **「連得上、只是第一次比較慢」被報成連不上。** 取主機金鑰是整條路徑上**第一個**連出去的
  動作，逾時卻只有 8 秒，比後面真正連線的 15 秒還短。實機量到同一台 OpenSSH 8.9
  第一次要 8 秒以上、第二次 1.08 秒、第三次 0.05 秒（第一次慢的常見原因是伺服器對來源
  做反解 DNS）。逾時改為與連線一致，訊息也講出可能原因與「請再試一次」。

## [0.5.239] - 2026-08-30

### 新增
- **偵測「裝置關聯可能過期」**（異常偵測新增一類）。使用者問：「日後 IP 如果被別的主機用，
  這邊還是會掛在這個裝置上嗎？」答案是會。關聯一旦寫下去就不再重新評估，位址被回收給另一台
  機器（DHCP 尤其常見）之後，關聯會**安靜地變成錯的**：畫面看起來正常，只是指到了另一台。
  現在會把「**MAC 的變更發生在關聯之後**」的 IP 挑出來：那是記錄下來的事實，不是推論。
  **刻意不自動解除關聯**：那同樣是猜。要不要拆是人的判斷，畫面會附上兩個時間點讓人自己確認先後。
- 交換器位置的兩個欄位改用 input group 排成一行。原本欄寬不夠時第二格會被擠到下一行，
  「@」孤零零留在右邊。

### 修正
- **通知點下去要真的帶你去該看的那一頁。** 「防火牆規則有異動」那則**完全沒帶連結**，
  點了只會停在原地；順手全掃一遍，又抓到兩則帶著**不存在的路由**（`/admin/audit`、
  `/admin/event-rules`，實際上在 `/audit`、`/event-rules`）。兩種壞法在畫面上一模一樣。
  加了守門測試：拿前端路由表當事實來源，逐一核對每一則通知有沒有帶連結、指的路由存不存在。
- **建議關聯裝置改成「攤開候選，由人挑」**。先前是一個「同時關聯其他同名 IP」的開關，
  但**同主機名稱不等於同一台機器**：DHCP 把位址回收給別台之後，IP 記錄上的舊主機名稱
  還留著。實機上一台筆電的名字散在九筆 IP 上，裡面有 Proxmox 的 VM 和一顆 ESP32。
  現在逐筆列出候選與**證據（MAC、廠商）**，MAC 相同的標示出來並預設勾選，其餘預設不勾；
  套用時伺服器**不信任客戶端送來的 id**，只接受它自己算出來的可寫、同名、未關聯集合。
- **IP 詳細資料的「裝置」欄顯示 UUID 片段**。名稱只從 `listDevices()` 那一頁（200 筆）
  查，剛建立或排序落在後面的裝置就查不到。改成**照 id 直接取那一台**。
- **機櫃圖：2U 裝置的名稱偏高半格**。名稱本來畫在「中間那一格」，而偶數 U 沒有正中間的
  一格。改成跨整台高度置中（並補回外框線的厚度，否則會整個往下偏 2px）。
  加了幾何比對的端到端測試：這種偏差截圖看不出來，只能量。
- **AI 巡檢的敘述會出現查不到出處的位址**。實機同一次就出現 `192.16CA.1.59`（模型把
  `198.51.100.59` 寫壞）與 `196.168.1.39`（合法但不存在）。這種錯誤看起來精確、語氣肯定，
  讀的人會照著去查。現在敘述裡對不上「依據資料」的位址一律拿掉（網段保留，那是在講範圍）：
  寧可少一句話，也不要留一個看起來像事實的錯誤。

### 變更
- **拓樸圖的「虛擬機」開關只留圖例那一個**。工具列與圖例各有一個、管的還是不同層次：
  圖例原本只是把節點藏起來，而虛擬機根本還沒被抓進來，按了不會有任何反應。
  現在圖例那個直接控制「要不要載入虛擬機」，狀態也跟著資料走。

## [0.5.238] - 2026-08-30

### 新增
- **IP 編輯時會建議建立/關聯裝置。** DHCP 的筆電會用同一個主機名稱散在十幾個 IP 上，
  每筆都手動建裝置、手動關聯是純粹的苦工。裝置欄下方現在會出現「建立裝置『X』並關聯」
  （或「關聯到既有裝置 X」），並可勾選**同時接上其他同主機名稱、尚未關聯的 IP**。
  **只是建議：不按就什麼都不會發生**（有測試專門盯著這點：看一眼建議不可以有副作用）。
  沿用既有的「不猜」規則：同名裝置對到多台就不給建議、既有關聯永不覆寫、批次只碰空的、
  每一筆都寫 IP 異動記錄與稽核；建立裝置維持管理員限定。
  「同名 IP 還有幾筆」的計數把可見性推進 SQL：先取再過濾會算進使用者看不到的資料。

### 修正
- 找既有裝置時原本用 IP 字串做**前綴**比對，`10.0.0.1` 會命中 `10.0.0.10`/`10.0.0.100`。
  改成精確比對：掛錯的裝置關聯比沒有關聯更難發現。

### 說明：SFTP 上傳中斷的結論
連日追查的上傳中斷，**根因是客戶端那台電腦的有線網卡**（改走 WiFi 即正常）：它的 TCP
已經接受了 85442 位元組要送，實際只送出 66820，剩下的**既不送也不重送**，二十幾秒後
自己送 RST。伺服器全程確認收到、視窗持續長大，另一台同網段機器灌 5 MB 只要 0.1 秒。

0.5.229~0.5.237 這一連串改動因此**不是**那個問題的修復，但都留著，因為它們各自成立：
主控台保活、pong 逾時放寬（慢速線路的真實風險）、上傳流量控制與自動探測路徑容量、
以及最重要的**逐段診斷紀錄**，正是它們把「連線已中斷」變成「第 49152 個位元組之後
沒有東西到達」，才有辦法收斂到網卡。

## [0.5.237] - 2026-08-30

### 修正
- **沒選地點也可以直接選機櫃**（裝置清單與裝置詳細資料兩個入口都是）。機櫃本來就屬於某個
  地點，那是查得到的答案，不該丟回去問人；選了機櫃會**自動把地點填上**。加了守門測試同時
  盯住兩個入口：同一個物件有兩處編輯介面時，只改一處是最常見的漏。

### 新增
- **上傳的「在路上資料量」會自己找出這條路徑的容量**：從 32 KiB 開始，順利就加倍（上限
  4 MiB），卡住就減半並重試同一個檔案。寫死一個小值等於讓所有人陪一條壞路徑吃虧：
  跨網路、往返 100 毫秒時，32 KiB 的窗只有約 320 KB/s。好的路徑幾個往返就爬到上限。
- 上傳資料框固定 16 KiB。實機量到 256 KiB 的框一送出就讓連線斷掉；真正要控的是**在路上的
  量**（一個 256 KiB 的框等於一次把 256 KiB 丟上路），框的大小本身不影響吞吐。

# 變更記錄

本檔記錄專案所有重要變更，格式大致依循
[Keep a Changelog](https://keepachangelog.com/)；版本對應
`frontend/package.json` / `backend/app/version.py`。

## [0.5.236] - 2026-08-30

### 新增
- **上傳改成「送一點、等伺服器確認收到、再送下一點」。** 伺服器每收到一段就回確認，
  客戶端把同時在路上的資料壓在一個小窗內。實機量到某條路徑連續送出的資料在大約 48 KB
  之後就整個被吞掉，只有這種送法過得去。

## [0.5.235] - 2026-08-30

### 修正
- **上傳的資料框改為 16 KiB：大的資料框會讓整條連線斷掉。** 實機量到的：同一條連線上，
  16 KiB 的資料框**7 毫秒**就送達伺服器，緊接著送出的 256 KiB 資料框**讓連線直接中斷**
  （伺服器只收到那 16384 位元組，關閉代碼 1006）；期間文字指令一路正常。
  這就是先前所有「上傳沒反應然後連線已中斷」的直接原因：每次都停在第一個大資料框。
- 框變小不會拖慢速度：資料是連續送出的，不會每框等一次往返；決定速度的是頻寬與遠端寫入
  的速度，不是框的大小。

## [0.5.234] - 2026-08-30

### 新增
- **上傳改成「先小後大、等確認再繼續」。** 伺服器每收到一段資料就回報收到多少；客戶端先送
  **16 KiB**，等到確認才放大到 256 KiB。實機遇過這種路徑：文字指令（小封包）一路正常，
  第一個 256 KiB 的資料框卻**一個都沒到達伺服器**，然後連線在二十幾秒後自己死掉。
  小塊走得通的話整個上傳就走得通；走不通則在 15 秒內講清楚，而不是讓人乾等。
- **送不到時的訊息會指出方向**：伺服器已回覆「可以上傳」代表它是好的，問題在這台電腦到
  伺服器之間，常見於 VPN/代理丟棄較大的封包，或瀏覽器擴充功能干擾；建議先試無痕視窗
  或換一條網路。含糊的「連線已中斷」會讓人往錯的方向查。
- 畫面上的上傳進度改用**伺服器確認的位元組數**，不再是「本機交出去多少」。這兩個數字在
  正常情況下一樣，出問題時差很多，而那正是唯一需要知道的時候。

## [0.5.233] - 2026-08-30

### 修正
- **主控台的回覆現在帶請求編號：「畫面說傳完了、伺服器一個位元組都沒收到」不再可能發生。**
  客戶端原本只有**一個沒有標記的等待欄位**：伺服器回任何一個 `ok`，都會解掉「當時正在等的那件事」。
  只要協定有一次錯位（回覆遲到、訊息重複、順序顛倒），成功與失敗就對調：實機日誌上是
  `written=0` 而畫面顯示「已送出 1.5 MB / 1.5 MB」並接著傳下一個檔案。加上編號之後，
  對不上的回覆會被忽略、該等的請求繼續等，於是「沒收到」會誠實地表現成「還在等」。
- **關閉 WebSocket 壓縮**（`--ws-per-message-deflate false`）。主控台搬的是檔案位元組，多半是
  已壓縮的封存檔與執行檔，壓縮在傳輸時換不到東西，卻在「瀏覽器呼叫了 send()」與「伺服器收到
  位元組」之間多疊一層**有狀態**、出錯時兩端都不會報錯的處理，還要逐框燒 CPU。

### 新增
- 主控台日誌補上**遠端開檔耗時**與**第一個資料框何時到、是什麼型別**。缺這兩項時，
  「遠端開檔很慢」和「資料根本沒送過來」在日誌上長得一模一樣。

### 測試
- 端到端測試會自己清掉產生的檔案。累積下來的檔案把清單撐到一頁裝不下，
  「剛上傳的那一列看得見嗎」就會為了無關的理由失敗：今天為此誤判了三次。

## [0.5.232] - 2026-08-30

### 新增
- **SFTP 主控台可以直接拖整個資料夾上傳**（含巢狀子目錄）。先前拖資料夾只會得到一句「略過」。
  現在遠端目錄結構會照著建好，檔案再放進去；順序反過來的話每個檔案都會因為父目錄不存在而失敗。
  單次拖曳上限 500 個檔案、最多 16 層，**超過會明講有幾個沒收進來**，不會安靜截斷。
- 後端 `mkdir` 新增 `parents` 選項（缺的中間層一起建、已存在視為成功）。少了它，
  客戶端得為每個已存在的目錄收一串假的失敗，而那些錯誤會中止進行中的上傳。

### 驗證
- **修復前後對照**（v0.5.231 的 ping 逾時）：在真正限速的連線上傳同一個 5.8 MB 檔案，
  預設 20 秒 pong 逾時**在 47.9 秒斷線、只寫進 1.8 MB**（關閉代碼 1006）；改成 600 秒後
  **104 秒完整傳完 5,831,130 位元組**。兩次只差這一個設定。
- ⚠️ 這個問題**只有壓不動的資料才重現得出來**：WebSocket 的 permessage-deflate 會把可壓縮的
  測試資料壓到幾乎不占頻寬，慢速連線根本塞不住，測試會假性通過。客戶失敗的檔案是 `.exe`。
- 端到端測試改為驗「資料夾連同巢狀內容真的上傳」，另加 `dropWalk` 單元測試
  （分批 `readEntries` 不可漏檔、超過上限要回報、`..` 與路徑分隔字元不收）。

## [0.5.231] - 2026-08-30

### 修正
- **主控台上傳大檔會在中途被伺服器自己切斷：這就是「連線已中斷」的真正原因。** 拖一個 5.8 MB 的檔案進 SFTP，26 秒後斷線；伺服器端記錄是「對方關閉連線」，既沒碰到上傳逾時，路徑上也沒有反向代理。真兇是 uvicorn 的預設值：**每 20 秒送一次 WebSocket ping，20 秒內收不到 pong 就切斷**。瀏覽器其實立刻就回了 pong，但那個 pong 必須排在**已經塞進同一條 TCP 連線的上傳資料後面**：上行慢的時候它就是趕不回來。檔案越大、線路越慢，越是必然失敗。
- 現在 ping 的間隔維持 20 秒（真的死掉的連線還是要收掉），但**等回覆的耐心放寬到 600 秒**，容得下 100 MB 上限在大約 1.4 Mbps 上行傳完。加了守門測試 `tests/test_ws_ping_timeout.py`，避免有人日後「順手改回預設」讓它安靜地回來。

### 新增
- **上傳位元組進度**：上傳中看得到「{已送出} / {總量}（%）」，斷線卡片也會寫出**中斷當下停在哪裡**。送出 0 位元組（問題在自己這台機器讀不到檔）和送出 95%（問題在連線途中）在畫面上本來長得一模一樣，而這兩件事要查的方向完全相反。
- 伺服器端補上上傳進度與中斷點的紀錄（每 4 MB 一行、斷線時記下已寫入位元組與關閉代碼）。

### 排除過的可能（都不是原因，記下來免得再查一次）
慢速上行本身、TLS 反向代理與其預設逾時、資料夾與檔案混拖、檔案大小、前端的送出背壓。本機在 2 Mbps 限速下經 nginx 反向代理傳同樣大小的檔案都會成功：**因為瀏覽器的網路層節流不會讓 pong 被排在後面，只有真實的慢速連線才會**。

## [0.5.230] - 2026-08-30

### 修正
- **上傳讀檔失敗時沒有告訴伺服器，於是整條連線被拖死。** 送出迴圈裡的 `file.slice(...).arrayBuffer()` 是**會丟例外**的：檔案在拖進來之後被移走、外接磁碟斷線、iCloud 上的檔案還沒下載回本機，都會在讀到一半時失敗。少了保護，例外會直接跳出上傳函式，「放棄上傳」的通知**不會送出**：伺服器還在等那些永遠不會來的位元組，使用者看到的是「上傳沒反應，然後連線斷掉」，而真正的原因在自己那台機器上。現在讀檔失敗一樣會通知伺服器，而且**說的是「讀不到這個項目」而不是「連線已中斷」**：後者會讓人去查網路，方向完全錯了。

### 新增
- **斷線卡片會顯示 WebSocket 的關閉代碼**。`1000` 是正常結束、`1006` 是連線被中途硬切（多半是中間的反向代理閒置逾時），兩者要查的方向完全不同。在這之前畫面上只有「連線已中斷」五個字，一點線索都沒有。
- **SFTP 連線內部的動作會留下日誌**：每個指令、每次上傳寫了多少/宣告多少/有沒有中斷，以及連線結束的原因與失敗操作的原始例外。查一次上傳問題查了三輪都只能用猜的，就是因為日誌裡「連線建立」與「連線結束」之間一片空白：一條連線內部發生什麼事，是這個功能最需要卻唯一沒有的資訊。**不記路徑**（那是使用者的檔名），只記動作、大小與結果。

### 驗證
新增瀏覽器端到端測試「資料夾＋檔案一起拖」：完整複製客戶情境（macOS 把資料夾回報成 256 位元組），驗資料夾被略過、檔案**逐位元組**比對正確、連線仍可操作。SFTP 全套 15 項端到端測試通過。

## [0.5.229] - 2026-08-30

### 修正
- **SFTP 主控台放著不動就會斷線：這才是「連線已中斷」的主因。** 從日誌看得很清楚：連線建立後**整整 60 秒零流量**，然後被切斷，過程中連一次上傳都沒有。60 秒是反向代理最常見的閒置逾時預設值。我們自己的 nginx 設了 3600 秒，但**使用者前面還可能有自己的反向代理**（Mode C 明確支援這種部署），那台不是我們能設定的。
- **根因是 SFTP 少了心跳，而其他主控台都有**：SSH/RDP/VNC 有 ping/pong、noVNC 有自己的保活封包，只有 SFTP 沒有。現在由**伺服器端**每 20 秒送一則極小的保活訊息。伺服器端比客戶端可靠（不受分頁被瀏覽器凍結影響），而且用**應用層資料**而不是 WebSocket 的 ping 控制框：控制框會被某些代理吞掉，資料框則一定會被轉發，不然它就不叫代理了。
- ⚠️ BMC 主控台目前**仍沒有**心跳（它是純轉發，注入資料會污染 SOL 內容），已列為已知缺口寫進測試清單。

### 驗證
連線後**閒置 90 秒**（超過 60 秒的常見逾時）：收到 4 則保活訊息，之後仍可正常列出目錄。

## [0.5.228] - 2026-08-30

### 修正
- **拖一個資料夾進 SFTP 會害整批上傳失敗**（客戶回報的真正根因）。判斷是不是資料夾用的是 `File.size > 0`，但 **macOS 交出來的資料夾 `size` 是 256**，不是 0，所以資料夾通過篩選、被當成檔案送去上傳，讀取內容時才失敗。錯誤訊息裡那個「已寫入 0/256 位元組」就是它。畫面上雖然顯示「略過 1 個資料夾」，實際上並沒有真的略過。
- 型別改用 `webkitGetAsEntry().isFile` 逐項判斷：**大小完全不能拿來判斷型別**。抽成 `utils/dropFilter.ts` 並附單元測試，其中一個案例就是「回報 256 位元組的資料夾」。
- **上傳前先確認項目讀得到**：送出任何東西之前先讀一個位元組，讀不到就直接回報「讀不到這個項目（資料夾請先壓縮）」並跳過，連線完全不會被驚動。原本的流程是讓伺服器開好檔案、等滿 30 秒逾時才清掉，兩個項目就是整整一分鐘的「畫面像當掉」。

### 驗證
- 協定層三個情境（連續兩檔/送到一半改送指令/宣告卻不送）全部通過
- **真實瀏覽器重現客戶情境**：同時放入一個回報 256 位元組的資料夾與一個 800 KB 檔案 → 資料夾被正確略過、檔案上傳成功且**內容逐位元組正確**、連線未中斷、後端 0 次例外

## [0.5.227] - 2026-08-29

### 修正
- **0.5.225 把 SFTP 上傳弄壞了：這是我們自己造成的回歸，向使用者致歉。** 那一版改寫上傳區塊時，「通知客戶端可以開始送」的那一行（`put_ready`）被整行弄丟：伺服器開好檔案就直接進入接收迴圈，客戶端卻永遠等不到許可，於是一個位元組都沒送、30 秒後逾時。**症狀跟原本要修的 bug 一模一樣**（「連線已中斷」），所以很容易被當成「還沒修好」而不是「修壞了」。已補回，並加上專門的測試：這種「刪掉一行就全壞、但看起來像老問題」的東西值得被釘住。

### 驗證（這次真的實測，不是只看程式碼）
用協定層的測試工具直接驅動 WebSocket，重現日誌裡的當機時序，並用真實瀏覽器一次上傳兩個檔案：
- 連續兩個檔案：都成功、大小正確；**md5 與來源完全相同**
- 資料送到一半改送指令（日誌當機情境）：連線存活、被打斷的指令照常執行、半成品已清除
- 宣告大小卻完全不送：逾時後連線仍可用
- 全程後端 **0 次** ASGI 例外

## [0.5.226] - 2026-08-29

### 修正
- **SFTP 上傳仍會讓整條連線斷掉，這次是從伺服器日誌抓到確切原因**（客戶回報，接續 0.5.224/0.5.225）：

  ```
  File ".../sftp_console.py", line 332, in sftp_ws
  File ".../starlette/websockets.py", line 128, in receive_bytes
  KeyError: 'bytes'
  ```

  `receive_bytes()` 在收到**文字**框時會丟 `KeyError`，整個 handler 當掉、連線關閉。而「客戶端在資料還沒送完就改送下一個指令」是完全可能發生的（某個檔案送到一半放棄，直接跳到下一個），伺服器卻對這件事毫無防備：使用者看到的是「連線已中斷」，真正的原因只是**對一個型別不如預期的框沒有防備**。前兩版加的逾時保護幫不上忙，因為對方是**立刻**送出下一個指令，根本輪不到逾時。
- 上傳迴圈改成自己判斷框的型別：是資料就寫入，是指令就結束這次上傳（清掉半成品）並**把那個指令留著照常執行**，使用者送出的動作不該無聲無息地消失。
- 客戶端送到一半放棄時，會明確送出 `put_abort` 告知伺服器，而不是若無其事地送下一個指令。
- 兩個新測試直接釘住日誌裡的那一行：上傳迴圈不可以直接呼叫 `receive_bytes()`，以及被打斷的指令不可以被吞掉。

## [0.5.225] - 2026-08-29

### 修正
- **SFTP 一次拖多個檔案，第一個失敗會把整條連線一起拖死**（客戶回報，接續 0.5.224）。真正的順序問題是：伺服器**先**回「可以送了」、**才**去開遠端檔案。開檔失敗時（實機上是遠端回「找不到檔案或目錄」），客戶端已經開始送二進位資料框，而伺服器跳去回報錯誤、回到主迴圈讀「文字訊息」，讀到的卻是那些資料框 → **協定錯位 → 整條連線死掉**，後面還沒上傳的檔案跟著顯示「連線已中斷」。現在改成**先開檔、成功了才叫對方送**；主迴圈也會把落單的資料框安靜丟掉，任何殘餘都能自己回到同步；前端收到錯誤會立刻停止續送。
- **選了機櫃還被要求選地點**（客戶回報）。機櫃本身就掛在地點上：選機櫃的下拉甚至顯示成「公司主機房 / R1」，地點就在眼前。能推的就不該再問：現在沒填地點時直接沿用機櫃的地點，只有「兩邊都填了卻互相矛盾」才擋（那代表其中一個是錯的，替使用者挑一個等於在猜）。這段邏輯原本在裝置清單頁與詳細資料的編輯視窗各寫一份，已抽成共用函式並補上單元測試：同一段邏輯有兩份實作時，通常只有一份會被改到。

### 新增
- **版本資訊頁的相依清單補齊並加上守門測試。** 那兩份清單（後端 Python、前端 npm）都是手寫的，會靜靜過期，而那一頁正是升級與稽核時用來核對「這台實際裝了什麼版本」的依據，漏一行不會報錯，只是安靜地不存在。現在測試會拿它跟 `pyproject.toml` / `package.json` 真正宣告的相依比對：少了就擋，列了卻沒宣告的也要有理由（目前只有 `pillow`，它是 RDP 選用相依 aardwolf 的傳遞相依）。前端清單順手從 11 個補到 20 個。
- **測試計劃新增「關聯欄位的邏輯」一節**：把「A 決定 B」的欄位逐項列出（機櫃→地點、子網路→區段、IP→子網路、VM→實體主機、U 位→機櫃高度…），並寫下判斷原則：**加任何「選了 A 就必須填 B」的檢核之前，先問 B 是不是從 A 查得到**，查得到就用推的，查不到才擋。

## [0.5.224] - 2026-08-29

### 修正
- **SFTP 上傳中斷會把整條連線卡死，而且會拖累整台服務**（客戶回報）。收上傳資料的迴圈是「還沒收滿就繼續等」，但**沒有任何時限**：客戶端在 `put_ready` 之後只要沒把宣告的位元組送完，伺服器就無限期停在那裡。實機症狀完全對得上：遠端出現一個 **0 位元組**的檔案（檔案已建立、一個位元組都沒寫進去）、畫面顯示「連線已中斷」、接著要再連線的請求逾時、整個介面很久才有回應。現在每個資料框有 30 秒時限，逾時就**只讓這次上傳失敗**並把那個空檔案清掉，連線繼續可用：一次上傳中斷不該逼人重連。
- **前端送檔案沒有背壓**：一次把整個檔案塞進瀏覽器的 WebSocket 送出緩衝，伺服器來不及消化時 Chrome 會直接切斷連線（拖兩個檔案就重現）。改成緩衝超過 4 MiB 就等它消化，並在每次送出前確認連線還在。
- **同一類問題全專案掃過一輪**：主控台的 WebSocket 有兩種等待，只有一種該加時限。**閒置等下一個指令**（終端機沒人打字）等好幾小時是正常的，加時限就是砍掉正常連線；**協定進行到一半在等對方**則不能無限等。後者除了上傳，還有五個主控台（SSH/SFTP/RDP/VNC/BMC）連上來之後等第一個設定訊息、以及 SSH 等使用者回答是否信任主機金鑰：全部補上時限（設定 30 秒、金鑰確認 180 秒）。少了它，只要開 N 條連線然後不說話就能佔住 N 份資源，而從外面看只像「系統很慢」。
- 新增守門測試：新的主控台若忘了替握手加時限會被擋下來；同一個測試也會擋住「順手把時限加到閒置迴圈」的相反錯誤。

## [0.5.223] - 2026-08-29

### 新增
- **拓樸圖的每一條線都說得出「這是誰說的」。** 圖上同時有兩種東西：有人登記過的（實體佈線、無線連線、IP 與裝置的連結）與推導出來的（FDB 說某個 MAC 在某個埠、ARP 說某台看得到某個網段、名稱剛好是某個 IP）。把兩者畫成同一種線，等於宣稱我們對它們有一樣的把握：那不是真的。每條邊現在帶 `evidence`，對應證據契約的層級：**有人登記 / 第三方監控回報 / 被動學到 / 名稱推測**，點開連線就看得到。
- **`inferred`（名稱推測）刻意不放進證據契約**：契約講的是**來源**，而「名稱看起來像某個 IP」不是來源、是猜測，必須跟其他三種分得出來。這種線在圖上畫成點線且較淡。
- **新增「只看已登記」開關**：一鍵拿掉所有推導的線，看清楚「確定的部分」到底有多少。實測很說明問題：在存取層視角下，該環境的線**全部**是被動學到或監控回報的，沒有一條是人登記的。
- 不動顏色與虛實來表達證據等級：那兩個維度已經各有意義（連線種類、是否直連），再疊上去只會讓人讀不出來。

## [0.5.222] - 2026-08-29

### 新增
- **稽核記錄的動作篩選改成可複選、可下拉挑、也可以直接打字。** 稽核動作有數十種而且會隨功能增加（光是上一版就多了 `group_member_add`、`cert_agent_key_rotate`），純下拉選不到新的、純輸入又要背名字。下拉的選項來自**資料庫裡實際出現過的動作**並附筆數，因為寫死清單一定會過期，而且過期的方式很難察覺：使用者只會覺得「篩選裡沒有這個動作」，不會知道是清單沒更新。
- **機櫃圖對外嵌入的設定介面**（管理 → 系統設定）：總開關、權杖檢視/複製、重新產生。重新產生會明講「所有既有的嵌入網址立刻失效」，否則別人的儀表板會突然破圖而查不出原因。

## [0.5.221] - 2026-08-29

### 新增
- **機櫃示意圖可以嵌入其他系統。** 一個網址就能拿到 SVG，別的儀表板（LibreNMS 的 widget 之類）用 `<img>` 直接顯示即可：對方不會跑我們的前端，所以圖改由後端產生（同一套幾何與配色，見 `services/rack_svg.py`）。
- **輸出 SVG 而不是 PNG**：PNG 要引進繪圖套件（cairo 之類），為了一張由矩形與文字組成的圖多一個系統相依不划算；SVG 在 `<img>` 裡一樣顯示，放大也不糊。
- **用圖片而不是 iframe** 是刻意的：本服務送 `frame-ancestors 'none'` 與 `X-Frame-Options: DENY`，iframe 本來就會被擋，而為了嵌入去放行特定來源，等於自己打開點擊劫持的面。

### 安全設計
- **兩道開關都要成立**：系統層啟用＋權杖，加上**逐機櫃**的「對外嵌入」開關（預設全關）。機櫃圖會揭露裝置名稱與位置，不能因為其中一櫃想分享就整批開放。
- **不存在的機櫃與「存在但沒開放」回完全一樣的回應**，否則拿著權杖就能列舉出有哪些機櫃。
- 權杖比對走常數時間；回應帶 `Content-Security-Policy: default-src 'none'` 與 `X-Content-Type-Options: nosniff`（SVG 可以夾帶腳本，而這張圖會被貼到別人的頁面上）；裝置名稱是使用者輸入，一律跳脫。
- 稽核只記「有沒有啟用、是否輪替權杖」，**不記權杖本身**：稽核記錄不該變成金鑰的另一份副本。

## [0.5.220] - 2026-08-29

### 新增
- **稽核覆蓋守門測試。** 走遍整個 API，找出「HTTP 方法會改資料、函式內也真的有寫入、卻沒有稽核」的端點。要例外必須寫進清單並附理由：讓「不記」變成一個需要說明的決定，而不是忘記。清單裡留下的都是刻意不記的（代理高頻回報、個人通知已讀與介面偏好等）。

### 修正
- **群組成員異動完全沒有稽核**，而群組上掛著權限：把人加進群組就是提權。原本那兩個端點連 `request` 都沒有，所以不只沒記做了什麼，**連是誰做的都不知道**。現在記成 `group_member_add` / `group_member_remove`，內容帶群組與被異動的使用者。
- **憑證代理的金鑰輪替與刪除沒有稽核**（`cert_agent_key_rotate` / `cert_agent_delete` / `cert_agent_update`）：那等同於改變誰能取到私鑰。刪除是**先記再刪**：刪掉之後名稱就取不到，稽核只剩一個 UUID 沒有意義。
- **憑證的設定異動沒有稽核**：上傳與刪除都有記，改設定卻沒有（記錄不含任何金鑰內容）。
- **ESXi 與 pfSense 的手動同步沒有稽核**，其他整合本來就有記 `sync`。

### 已確認完整（本次查核）
- 主控台連線：SSH/RDP/VNC/noVNC/BMC 都有 `session_open` 與 `session_close`（含連線時長），SSH 另記主機金鑰釘選；SFTP 除了開關連線，**每一次上傳、下載、刪除、更名、建資料夾都有紀錄**（含路徑與位元組數）。
- 登入成功與失敗、TOTP 啟用停用、密碼變更、OIDC/SAML 登入都有紀錄（寫在 `services/auth.py`）。

## [0.5.219] - 2026-08-29

### 修正
- **一批網路設備被誤判成「查不出接在哪台交換器」。** 原本的判準是「埠上 MAC 數超過 4 就當上行埠」，但 AP、虛擬化主機、下游笨交換器的埠上本來就會有幾十個 MAC：**那正是它們插的地方**。實機上六台網路設備全部因此落到未知區，其中一台 AP 的埠上有 35 個 MAC（那是它的無線用戶端）。改用**包含關係**判斷：離裝置最近的埠，它背後的 MAC 集合會是外層埠的真子集（實機驗證：該 AP 的 35 個 MAC 正是上行埠 144 個 MAC 的子集）。找不到唯一最內層埠、或只在單一大埠上看過一次時仍然不猜：實機上有台路由器同時出現在四個埠，那種就是真的分不出來。另外，推導時要看**全部**的側錄資料而不只是畫得出來的交換器：內外層的比較靠的正是上行埠那份「什麼都看得到」的清單，而上行的那台交換器常常因為管理 IP 在別的網段而被子網路篩選擋掉；可見性只在畫線時才判斷。實機上這兩項合計讓某個網段的存取層邊從 6 條增加到 18 條、已定位裝置從 7 台增加到 19 台。

### 變更
- **拓樸圖預設改為「只看子網路」**：那是進來就看得懂的一張圖，要看實體位置再自己切視圖。
- 圖例的「虛擬機」移到「伺服器 / 其他」右邊。

## [0.5.218] - 2026-08-28

### 修正
- **混合視角裡有一排裝置看起來像斷線。** 它們其實是「在這個網段、但查不出接在哪台交換器的哪個埠」：只用「畫在框裡」表達不夠，看起來就是一排沒有任何連線的裝置。現在框裡會再開一個講明白的次區塊「同網段・查不出接在哪台交換器」把它們收進去；框裡完全沒有存取層資訊時不分區（沒有對比就沒有意義）。
- **上方選子網路的下拉，選越多就越高、把整個版面撐開。** 標籤改成單行折疊（超出的收成 +N），工具列高度固定在 34px，選幾個都一樣。

## [0.5.217] - 2026-08-28

### 新增
- **拓樸圖畫得出虛擬機跑在哪台實體主機上（預設關閉，要自己勾）。** 實機上有 149 台 VM、全部知道自己在哪個節點，卻一台都沒出現在圖上：在以虛擬化為主的機房裡，那等於圖上少了大半的東西。勾了「虛擬機」之後，每台 VM 會貼在它所在主機的正下方，並且跟主機同屬一個網段框。**預設不開**是因為一次會多出上百顆節點，圖會被淹掉。
- 對應方式是拿 `virtual_machines.node`（PVE 節點名/ESXi 主機名）比對裝置名稱（不分大小寫）：實機上 5 個節點名全部對得上。⚠️ `virtual_machines.device_id` 指的是 **VM 自己**對映到的裝置、不是它的實體主機，這兩個很容易搞混；VM 若已經對映成一台裝置，就用那顆既有節點連到主機，不會讓同一台機器在圖上出現兩次。
- 找不到實體主機、或名稱對到多台裝置的 VM **不畫**：這個功能回答的是「跑在哪台上面」，一顆連不到任何東西的點回答不了那個問題，只會變成雜訊（同「只看存取層」的處理）。

## [0.5.216] - 2026-08-28

### 修正
- **匯出到另一台機器再匯入時，裝置會少掉一大半**（客戶回報）。匯入照外鍵相依序逐表寫入，但有六個欄位是**往後指**的：`devices.primary_ip_id` 指向排在它後面才匯入的 `ip_addresses`，而 `sections.parent_id`、`subnets.master_subnet_id`、`device_ports.peer_port_id`、`contact_groups.parent_id`、`tenant_groups.parent_id` 指向同一張表的其他列。輪到寫那一列時目標還不存在 → 外鍵違反 → **整列進不去**。看起來像隨機掉資料，其實很有規律：設了主要 IP 的裝置全掉、沒設的都在；巢狀區段與巢狀子網路則依匯出順序掉一部分。現在這些欄位會先留空、等所有表寫完再補回去（前後兩趟），連結不會遺失。
- **匯入畫面即使有整列寫不進去，也一律顯示綠色「匯入完成」**。失敗筆數只是表格裡的一欄，客戶因此是事後才發現裝置少了一半。有寫不進去的列時改顯示警示、講明「這些列是整筆沒有進去」，並直接列出前幾筆失敗原因（那才是可以回報給我們的東西）。
- **機櫃裡點另一台機器時，「連接埠 / 佈線」還停在第一次點的那台**（客戶回報 0.5.208）。機櫃圖點裝置會導到同一條路由 `/devices/:id`，只換參數時 Vue 不會重建元件、只是換 prop，而這個面板只在掛載時抓資料。隔壁的電源埠面板與可用性長條圖本來就有 watch，就它漏了。

## [0.5.215] - 2026-08-28

### 變更
- **混合視角把網段和交換器真的合成一組，不再是兩組線。** 上一版雖然把網段放到交換器下面，但每台主機仍然被畫兩條線（一條到交換器、一條到網段），同一件事講兩次，線還互相打結。現在網段是一個**框**，它的成員（含交換器）畫在框裡，「屬於這個網段」用包含關係表達而不是連線。
- **多台交換器的網段不會挑一台掛上去**：一個網段就是一個廣播域，本來就橫跨核心與接取交換器，所以框把它們**全部**包進來，骨幹線畫在框內。查不出插在哪個埠的成員置中排在整個框底下，而不是硬掛在第一台交換器下面（沒有資訊說它們屬於哪一台，挑一台就是編造）。
- **跨多個網段的裝置不放進任何一個框**（路由器/防火牆）：塞進去等於宣稱它只屬於其中一個。它們維持原本的 L3 連線，一眼看得出是跨網段的那幾台。
- **有 FDB 但自己沒有 IP 記錄的交換器**會被併進「它的主機全都所屬」的那個框，否則交換器在框外、主機在框內，一堆線穿過框線，看起來像壞掉。主機跨多個框時維持在框外（那是真的跨網段交換器）。

### 修正
- **一進拓樸圖東西被拉太遠、整張圖縮到看不清字。** 三個原因都量到了：主機用半圓扇形排列會隨數量把圖拉寬（實測 8 台主機 ×3 台交換器＝寬 2274px、縮放 0.53），改成交換器上方的網格後降到 1477px、縮放 0.73；成員固定 6 個一列會讓大網段排成十幾列的長條，改成開根號維持接近方形；框外的節點原本散到很遠，一顆就足以把整張圖的縮放拉小。
- **骨幹線從第三台交換器身上穿過去、埠名剛好蓋在那台的名字上。** 交換器的左右順序改成「有骨幹相連的排在一起」，埠名也往線上方挪開。

## [0.5.214] - 2026-08-28

### 新增
- **拓樸圖可以選視圖了。** 同一批資料有兩種完全不同的看法，硬合成一張圖只會兩邊都難看：子網路視角回答「誰在哪個網段」，存取層視角回答「誰插在哪台交換器的哪個埠」。現在工具列上直接選：**自動（混合）/以交換器為中心/只看存取層（FDB）/只看子網路**。
- **以交換器為中心的版面是自己算座標、不是換一種力導向。** 力導向沒有「上下」的概念，表達不出「交換器在中間、機器在上、網段掛在交換器下面當做一起」這種語意。間距會跟著實際節點數縮放：寫死大間距的話，節點少時整張圖會被縮到看不清標籤（版面「結構對」和「看得懂」是兩回事，量過才知道）。
- **自動模式的規則**：該範圍有存取層資料就以交換器為中心、子網路掛在它下面；沒有就退回子網路為中心。選了「以交換器為中心」卻沒有 FDB 資料時同樣退回：畫不出來的東西不硬畫。

### 變更
- **存取層 (FDB) 勾選框預設改為不勾。** 它會把所有端點拉進圖裡，一開就變得很密。要看的人自己勾，或直接選「只看存取層」視圖（那個模式會自己開）。
- **「只看存取層」不再畫查不出位置的裝置。** 在這個視角下，沒有 FDB 資訊的裝置沒有東西可說，畫成飄在旁邊的點只是雜訊：實機上 105 台裝置只有約 10 台有 FDB，其餘 95 顆孤點會把整張圖的縮放拉爆，還讓人誤以為那代表「未連線」。

## [0.5.213] - 2026-08-27

### 新增
- **拓樸圖畫得出存取層了：哪台機器掛在哪台交換器的哪個埠。** 資料一直都在（LibreNMS 抓回來的 FDB 表），但拓樸圖從來沒用過它：檔案開頭的說明甚至寫著「以 device + cabling + FDB 拼出 graph」，實際上一行都沒讀。現在會依 FDB 推導兩種線：**存取層**（機器 ↔ 交換器埠）與**交換器骨幹**（交換器之間怎麼接）。LLDP/CDP 那張表沒有資料源，FDB 是目前唯一能自動畫出骨幹的來源。
- **推導不能只看得像就畫**，所以有三道守門：①一個埠上 MAC 數超過門檻＝上行埠，上面的機器不會被畫成插在那個埠；②同一個 MAC 對到多台裝置（重疊網段）就不猜；③兩台交換器要**互相**在自己的埠上看到對方、**且兩個埠背後的機器不重疊**，才算直連，少了第三個條件，A 接 B、B 接 C 的串接會被畫成 A 與 C 也直連。
- **「直連」與「在這個埠後面」畫成不同的線**：埠上只有一個 MAC 才是實線（真的插在上面）；埠上有好幾台就是虛線（可能底下接了笨集線器，或那是一台跑著多個虛擬機的主機）。實機上這個差別看得到：同一批機器同時掛在兩台交換器的不同埠上，全畫成直連就是說謊。

### 修正
- **整合連不上時只顯示 `transport: ConnectError`，等於沒說。** 名稱解析不到、連線被拒、路由不通、TLS 憑證驗不過：四種完全不同的問題在畫面上長得一模一樣，處理的人只能一個一個猜。原因其實就在例外底下（`socket.gaierror`/`ssl.SSLCertVerificationError`），只是被丟掉了。現在會顯示成 `transport: ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] ...` 這樣。全專案 **21 處**都是同一個寫法（LibreNMS/Zabbix/Wazuh/pfSense/FortiGate/Proxmox/DNS/SSO/AI），一次修齊。憑證問題特別容易被誤判成網路不通，因為 httpx 把握手期的 SSL 錯誤也包成 `ConnectError`、而且外層訊息可能是空的：有一個測試專門釘住這個情況。
- **vCenter 同步會因為網段名稱太長而整批中斷**（issue #25，感謝 eric700928 回報）。NSX-T 產生的 portgroup 名稱裡嵌著 UUID（實測 78 字元），撞上 `vm_interfaces.bridge` 的 64 字元上限，整輪同步以 `StringDataRightTruncationError` 收場。外部平台的名稱長度不是我們能決定的，給它一個自己猜的上限就是在賭：`bridge` 與 `node`（ESXi 主機是 FQDN，最長 253 字元）都改成不設限（migration 0129）。

### 變更
- **發版前的安全檢查涵蓋到掃描代理與維運腳本。** bandit 規則（ruff 的 `S` 規則集）原本只掃 `backend/app/`，但 `agent/` 與 `scripts/` 底下的程式是在客戶機器上以實權跑的，反而不在任何檢查範圍內。順手修掉其中唯一真正值得修的一項：代理啟動時會驗 `JT_IPAM_URL` 的協定，不再讓打錯的設定值把每次輪詢變成本機檔案讀取（還帶著代理金鑰）。

## [0.5.212] - 2026-08-27

### 修正
- **SFTP 的權限欄改用等寬字型。** `drwxr-xr-x` 每個位置都有固定意義，用比例字型排出來各列對不齊，要判斷某一位是不是 `w` 得一個字一個字數。附帶修掉根因：那個欄位其實早就掛了 `class="mono"`，但一來該樣式規則只作用在 `input`，二來 render function 產生的節點在表格內部、拿不到本元件的 scoped 樣式作用域，看起來有設定、實際完全沒生效。改成 inline style。
- **裝置頁的「全部子網路」下拉比同一列的搜尋框與按鈕矮一截。** 那個下拉寫了 `size="small"`、旁邊卻是預設尺寸。已在真實瀏覽器對全站 18 個清單頁做一次工具列量測掃描，確認只有這一處同列高度不一致。

## [0.5.211] - 2026-08-27

### 修正
- **SFTP 工具列的排序模式下拉比旁邊的控制項矮一截、也沒有 icon。** 少給了尺寸就跟著元件預設值走，結果同一列裡有兩種高度；其他控制項都是「icon + 文字」，只有它是純文字。改成與相鄰的篩選框同尺寸並在選中值前面掛排序 icon（下拉箭頭保留，那是「這是可以展開的」的提示）。已在真實瀏覽器逐一量測工具列七個控制項確認同高、同頂端位置。

## [0.5.210] - 2026-08-27

### 新增
- **SFTP 檔案清單可以選「資料夾優先」或「檔案資料夾一起排」。** 兩種慣例都有道理（檔案總管會把資料夾分組，`ls` 不會），所以做成偏好而不是替使用者決定，並且存在個人偏好裡，換一台裝置登入仍是同一個習慣。「資料夾優先」在**升冪與降冪都成立**：把分組寫進比較函式的話，一切成降冪資料夾就會跑到最下面，那不是任何人要的行為。為此排序改成自己做，因為表格元件的 sorter 拿不到排序方向。

### 變更
- 依大小或修改時間排序時同樣遵守所選模式；先前只有名稱欄會把資料夾分組，換個欄位排序時分組規則就悄悄變了。

## [0.5.209] - 2026-08-27

### 新增
- **證據來源現在有契約。** 每個來源在同一個地方宣告兩件事：屬於哪一層（人為宣告/主動探測/第三方監控/被動學到），以及**它的證據會不會過期**。`learned` 這一層（ARP、FDB、DNS、虛擬化設定）一律不會過期，因為它們回答的是「這個對應曾經被學到」，不是「機器現在活著」。守門測試會擋下任何沒宣告就被用在優先序裡的來源：新增整合時必須先回答這個問題，而不是在正式環境上才發現答案。這是「關機的 VM 顯示 52 天全綠」那件事的結構性版本：這個知識原本散在各模組的字串比對裡，新來源會安靜地落進最先命中的那個分支。
- **位址釋放後的冷卻期。** DNS 記錄與各級快取、防火牆規則、ACL、憑證 SAN、監控設定，在位址被釋放之後都還指著它；馬上配給別台機器會造成最難查的那種故障。現在釋放會啟動 30 天冷卻（可設定，0＝停用）：配發不會提供它、手動建立會被擋下並附上前一手的主機名稱與到期日，管理員可以對個別位址提前解除（解除是記錄下來、不是抹掉）。紀錄刻意獨立成表，因為實務上「釋放」就是把那筆 IP 刪掉，附在原記錄上的註記會跟著消失。
- **事件規則：事件 → 條件 → 動作。** 原本 webhook 只能訂閱事件名稱，但實務上要的幾乎都是有條件的（「新增的網段描述含 Production 才通知」、「未授權 IP 落在伺服器網段才告警」）。條件是結構化欄位，由程式解讀、不執行任何東西：規則是使用者輸入，運算式語言等於一條帶著資料庫連線的注入路徑。同一類理由下刻意不支援正規表示式（一條規則就能讓每次分派卡住）。形狀不對的規則會被標記並跳過，而不是安靜地什麼都不做；試跑只回報會不會命中，不會真的送出任何東西。
- IP 生命週期狀態新增「準備退場」與「隔離中」，既有字彙不變。

### 變更
- 五個來源優先序模組（主機名稱、MAC、OS、裝置名稱、型號，共 661 行）其實共用同一個骨架：設定鍵、來源清單、預設順序、停用清單、60 秒快取、排序正規化。那一半現在收斂成一個模組，五個各自只留真正不同的部分。複本正是「新來源在四個地方登記了、第五個忘了」的成因。

### 修正
- 測試之間用來清除優先序快取的 fixture，自從快取搬家後就一直在**安靜地什麼都不做**，因為它用 `getattr(..., "_cache", {})` 這種容錯寫法去找。測試因此互相污染，症狀是「某支測試偶爾失敗」。現在直接 import 共用快取，下次搬家會直接炸掉而不是默默失效。
- 結構化的 API 錯誤內容會顯示其中的訊息，而不是 `[object Object]`。

## [0.5.208] - 2026-08-26

### 修正
- **系統設定的分類區塊看起來不像卡片了。** 把它們從那張大卡片裡拆出來之後，只剩邊框、沒有自己的卡片底色，等於直接坐在頁面背景上，所以底色看起來不對、卡片也像消失了。現在每個分類都是真正的卡片元件，底色在淺色與深色模式下都與站上其他頁面完全一致；會跑掉正是因為先前用手刻的樣式去模仿卡片。

## [0.5.207] - 2026-08-26

### 新增
- **「上線」要採信哪些證據，現在是可以設定的**（管理 → 系統設定 → 上線判定）。掃描代理探測與 LibreNMS 裝置狀態預設開啟；**ARP 預設不勾**：它證明的是某個 MAC↔IP 對應被學到過，不是機器現在活著，而且 LibreNMS 的 ARP API 完全不回時間，來源設備的快取不會過期，關機的機器可以一直看起來上線。同時修掉一個不一致：後端重算原本把閾值寫死 30 分鐘，設定頁卻讓你改，現在真的跟著設定走。
- **AI 對話可以中途停止。** 中止請求會關閉連線，而連線一斷，LLM 伺服器那端也會跟著停止推論，不會繼續產生一段沒有人要看的答案。

- **對話會說明現在在做什麼。** 一個旁邊什麼字都沒有的轉圈圈，和當機看起來一模一樣，而這種回答本來就可能要花數十秒。狀態列現在會講出目前階段：連線中、模型思考中（含已產生多少字）、正在執行哪個工具、整理查到的資料、產生回答中，並附上第幾輪查詢與已經過幾秒。工具名稱會轉成看得懂的說明，而不是丟一個英文代號。思考階段是後端新回報的：先前模型在思考時完全不會產生事件，畫面就在最久的那一段完全空白。

### 修正
- **舊的狀態轉換不會因為任何來源重新出現就又被填成綠色。** 光把 ARP 降級還不夠：那台機器一開機、掃描代理看到它，「這個位址有來源」就再度成立，推估又會把先前關機的五十天填滿綠色。現在要把狀態往後延續，**那筆狀態宣稱的來源必須現在還在**：記成「上線（LibreNMS）」的轉換，不會延續到一個連一筆 LibreNMS 證據都沒有的位址上。
- **AI 對話可能回一則空白訊息。** 當模型既沒有輸出文字、也沒有呼叫工具（通常是只吐了思考內容，或撞到輸出長度上限），空字串會被原樣送回，畫面上只顯示「(沒有回應)」，看不出發生什麼事。現在會再要求它直接作答一次；若仍然是空的，就講清楚是哪一種情況、以及該調整什麼。

### 變更
- 系統設定頁不再是「大卡片裡面塞一堆小卡片」：每個分類各自一張卡片、內容撐滿寬度，欄位在寬螢幕上排成三欄。

## [0.5.206] - 2026-08-25

### 修正
- **一台已經關機好幾週的機器，可用性可以顯示 52 天全綠。** 兩件事疊在一起造成的。第一，ARP 被當成帶時間的存活證據：LibreNMS 的 ARP API 根本不回任何時間欄位，所以只要某個位址出現在清單裡，就會被蓋上同步當下的時鐘，也就是說，某台設備 ARP 快取裡沒清掉的一筆（這次是一台無線 AP），會讓它永遠看起來「剛剛才看到」，不管機器有沒有在跑。實機上這類位址的時間戳記**一模一樣到微秒**，那是同步的時鐘，不是逐台的觀測。第二，可用性長條圖會把最後一個已知狀態一路往後填，於是七月那一筆轉換，把之後每一天都畫成綠色，中間沒有任何一次實際觀測撐著。
- ARP 證據現在與 LibreNMS 裝置狀態分開存放，並獨立成一個狀態等級 `online (arp)`。它仍然算上線（學到的 MAC↔IP 對應是真實資訊），但介面上會標示出來並說明它為什麼可能比機器活得久，而且**可用性長條圖不再把「只有 ARP 撐著」的日子畫成綠色**。要把狀態往後延續，現在需要一個真的會過期的證據來源（掃描代理實際探測、LibreNMS 裝置狀態）；沒有的話，本身沒有觀測的日子就是灰色，不是綠色。
- 升級時會依指紋把既有資料分開：`last_seen_librenms` 恰好等於該位址 ARP 時間戳記的，就是由 ARP 那條路徑蓋出來的，會一併搬正，讓這個區分適用於歷史資料，而不是只對之後的同步生效。

- **可用性改為逐日記錄，不再靠推估。** 就算把 ARP 降級，只要任何一個存活來源重新出現，一筆舊轉換仍然可以把好幾週填成綠色，因為「這個位址有沒有會過期的來源」是逐位址的旗標，不是逐日的事實。這次的整合正是如此：VM 一開機，掃描代理幾分鐘內就看到它，推估就會把先前關機的五十天一併填綠。現在每輪同步都會逐一記下當天實際觀測到什麼，有記錄的日子一律以記錄為準、不再推估；當天唯一證據是 ARP 的則是灰色。長條圖上會標出逐日記錄的起點，讓推估與觀測不會被混在一起而看不出來。

### 新增
- 新的異常分類「**僅 ARP 看得到**」：看起來上線、但唯一在說話的來源是 ARP，而掃描代理與 LibreNMS 裝置狀態從來沒看過它。這正是最會誤導人的那一類記錄，值得逐一確認，而不是照單全收。

## [0.5.205] - 2026-08-25

### 新增
- **瀏覽器終端機裡的網址可以直接點了**，包含被 TUI 切成好幾列的那種。真正棘手的正是這一種：像 Claude Code 這類程式會自己算寬度、一列一列把網址寫出來，那些列在緩衝區裡是各自獨立的邏輯行。標準的連結套件只跟著終端機自己的折行走，遇到這種網址根本不會變成連結，而用滑鼠選起來複製，中間會夾帶換行，貼出去就是一條壞掉的網址。現在兩種折行都會接回來：終端機自己折的（靠折行標記），以及程式自己斷的（上一列寫滿到最後一欄、下一列從第 0 欄開始又是網址字元）。後者是啟發式判斷，所以刻意收得很緊：遇到空白就停、最後一列的剩餘若是另一段文字而非補白就整個放棄，而且**滑鼠移上去會在終端機底部顯示組出來的完整網址**，讓人在點下去之前就看得到實際目標。只開 http 與 https、開在新分頁且不帶 opener，因為那些文字是遠端主機控制的。SSH、BMC 序列與 Proxmox 主控台三個畫面都適用。
- 選取這種被切斷的網址複製時，剪貼簿會拿到接好的完整網址。只有在「拿掉換行後正好是一條網址、中間沒有其他空白」時才這麼做，其餘一律原樣，不去動使用者複製到的東西。

### 修正
- 終端機改用 Unicode 11 寬度表。框線字元與 emoji 的寬度算錯會讓 TUI 的版面整片偏掉，而版面一偏，畫面上看到的位置就跟底下緩衝區的欄位對不起來：選取會歪掉的根源就在這裡。

## [0.5.204] - 2026-08-24

### 新增
- **稽核鏈改為定期驗證，並錨定到資料庫外面。** 雜湊鏈能證明的是「中間」沒有任何一筆被改過或刪過，但它偵測不到入侵者實際上最會做的那件事：把尾巴切掉。刪掉最後 N 筆之後，剩下的部分驗起來完全正確。現在每一輪同步都會驗證整條鏈，並把最新一筆的雜湊、id 與總筆數附加到 `/var/lib/jt-ipam/audit-anchors.jsonl` 以及系統日誌。之後只要那個被錨定的位置不見了、雜湊被換過、或總筆數變少，所有管理員都會收到告警，並指明是三者中的哪一種。驗證是增量的：從上次錨定處接續，不必每輪重走整條鏈。測試裡有一支刻意把尾端截斷、並斷言「單靠鏈驗證仍回報完整」，讓這個模組存在的理由不會被下一個人默默忘掉。
- **Zabbix 整合。** Zabbix 是台灣裝機量最大的開源 NMS，這裡的定位是 LibreNMS 的**補充**而非替代：它提供主機↔IP 對應、把存活狀態當成 `effective_status` 的第三個證據來源、維護狀態（維護中的主機不該被當成失聯告警），以及監控涵蓋缺口（IPAM 知道主機名稱、Zabbix 卻沒在看的位址）。刻意不承諾的是 ARP/FDB：那不在 Zabbix 內建資料裡，得靠各站台自訂 SNMP 項目。認證支援 API token（5.4 以上）或帳號密碼，兩者都加密存放。與其他整合一致：只標既有位址、遵守限定子網路範圍、查詢一律 `limit(1)`，避免重疊網段炸掉整輪同步。

### 安全性
- **相依套件漏洞：85 項降到 1 項。** `pip-audit` 掃出 17 個套件有安全通報，其中好幾個就在請求路徑上：starlette、aiohttp、python-multipart、pyjwt、cryptography、pillow。全部升級，並在 `pyproject.toml` 標定最低版本，讓全新安裝不會又裝回有漏洞的版本。唯一剩下的是間接相依的 `diskcache` 5.6.3，上游目前還沒有修正版本。

### 修正
- **同一交易內寫入的稽核記錄全部接到同一個前置雜湊。** `append_audit` 只 add 不 flush，而正式 session 是 `autoflush=False`，於是批次操作一次寫好幾筆時，每一筆讀到的「前一筆」都一樣：這是**寫入端造成的真實斷鏈**，不是有人動過資料。線上已累積 28 個這種斷點，其中 26 個來自 NAT 批次刪除。現在同一交易內每一筆都會接在前一筆後面。沒有測試抓到這件事的原因值得寫下來：測試 fixture 用的是 SQLAlchemy 預設的 `autoflush=True`，正好把問題蓋掉；回歸測試已改為比照正式設定關閉它。
- 新增 `JT_IPAM_AUDIT_CHAIN_BASELINE_ID` 指定驗證起點。既有站台會有一段再也驗不回來的記錄（上述寫入端 bug 留下的斷點，以及我們自己線上那 1,953 筆集中在同一天、由不同版本程式寫入的端到端測試流量），而改寫歷史雜湊來「修好」它，本身就是竄改。因此改為明確劃一條線，並且每輪都記一行警告說明哪一段沒有被涵蓋，讓這個折衷看得見、而不是安靜地被跳過。

## [0.5.203] - 2026-08-24

### 新增
- **PVE 防火牆分頁現在看得到規則本身。** 原本只對每台 guest 給判定結果卻不給證據，最直覺的問題（這台到底設了哪些規則）反而答不出來。現在每一列都可以展開看規則，guest 自己的排在前面，同樣作用在它身上的資料中心與節點規則接在後面，各自標明來自哪一層。停用的規則會標示出來，引用安全群組、IPSet 或 alias 的規則可以展開看內容：只給一個名稱等於什麼都沒說。另外加了「規則數」欄，一眼就看得出哪些 guest 身上有規則。

### 變更
- 繁中用詞：姿態 → 防護狀態。前者是 posture 的直譯，不是台灣的講法。

## [0.5.202] - 2026-08-24

### 變更
- PVE 防火牆分頁補上與其他分頁一致的表格配備：篩選框、姿態下拉（每個選項帶自己的筆數）、可排序的欄位標題、欄位選擇與匯出。姿態統計改為依風險排序的四張等寬卡片，取代大小不一的標籤列，選中的一張會加上外框。

## [0.5.201] - 2026-08-24

### 新增
- **Proxmox VE 防火牆同步。** 東西向那一層原本完全看不到：資料中心、節點、guest 三層寫的規則從未進到 IPAM，於是一台 guest 可能看起來沒人管、實際掛著十幾條規則，也可能看起來有保護、實際一條都沒生效。決定規則生不生效的有三個開關，現在全部讀進來並合併成單一姿態：叢集開關、guest 開關，以及**每張網卡的 `firewall=1`（它在 VM config 裡，不在防火牆 API）**。預設政策比規則本身更決定結果（`policy_in=ACCEPT` 加零條規則就是完全不設防，但規則清單看起來乾乾淨淨），因此連同「這個值是明設還是繼承」一起記錄，因為 API 不會回傳從未設定過的欄位。安全群組、IPSet 與 alias 都會展開（guest 層同名會遮蔽叢集層），解析不到的成員標示出來而不是丟掉，丟掉會讓規則看起來比實際更嚴格。刻意**不**併進對外開放服務清單：PVE 規則不代表從外部可達。
- **網路探測可以指定由掃描代理執行，而不是從伺服器。** 伺服器只看得到自己那一段網路，要驗證客戶站台內部通不通就得從那個網段裡面打。由於代理只由內往外連，請求以工作佇列傳遞：後端建立、代理長輪詢領取、當地執行、回報結果。**限管理員**，因為這等於在別人的網路裡發封包：探測種類限於 ping/tcp/traceroute/rdns，目標必須是合法位址或主機名稱，參數一律以陣列傳遞絕不經過 shell，沒有代理領取的工作會過期作廢，而且**代理會自己重新驗證一次**，不信任後端交給它的內容。

## [0.5.200] - 2026-08-23

### 修正
- **單一 IP 的異動記錄會累積到數千筆，而且什麼也沒說明。** 兩個 Wazuh 代理登記了同一個位址，每輪同步互相覆寫主機名稱、各寫一筆記錄：實機上有個位址十天內翻了 620 次，最嚴重的一筆累積 1,838 筆且全是同一種事件，把真正有人動過的編輯完全埋掉。Wazuh 同步改為比照 Proxmox 收斂到同一個名字；`log_change` 另外會捨棄「上一筆剛好是自己反向、且在十分鐘內」的記錄：淨效果是零，記兩筆只是噪音。
- **交換器位置無法正確編輯。** 儲存格式是 `交換器 / 埠`，唯讀畫面卻顯示成 `交換器@埠`，照著畫面打的人會存成顯示不出分隔的一整串。編輯改為交換器與埠兩個輸入格、中間顯示 `@`，存檔時組回正規格式；欄位也明確說明此值由 LibreNMS 同步維護，手動填的會在下次同步被覆寫。

### 變更
- IP 詳細資料的異動記錄區塊：標題顯示總數、可依事件類型與來源篩選（選項各自帶筆數）、並以每頁 50 筆分頁取代無止盡的「載入更多」。端點改回傳總數與可用篩選值而非裸陣列：背後有 1,838 筆時，只給一頁資料等於沒告訴讀者他沒看到多少。

## [0.5.199] - 2026-08-22

### 變更
- **FortiGate 整合移除 Beta 標示。** 當初標 Beta 是因為只能照文件實作、沒有實機可驗；後來在客戶實機上驗證過，也因此找出並修掉兩個真正要緊的缺陷：單一端點讀不到會中止整台同步（0.5.195），以及 FortiOS 會把多份 JSON 串在一起回應（0.5.196）。容錯解析與區段隔離都保留，拿掉的只是標示。

## [0.5.198] - 2026-08-20

### 變更
- 對外開放服務的兩個頁籤改為對稱用語：「以 IP 檢視」與「以 FQDN 檢視」，不再一個是完整句、一個只有縮寫。

## [0.5.197] - 2026-08-20

### 新增
- **對外開放服務可以用名字看**：新增 FQDN 頁籤，以名稱檢視同一批資料，名稱來自 IPAM 已同步的 DNS 記錄（A/AAAA 直接命中，CNAME 別名往上追最多三層）。**不做即時解析**：稽核清單必須可重現，不能取決於外部 DNS 今天回什麼。沒有 DNS 名稱的開口會在 FQDN 視角明確標出筆數，避免把一頁當成全貌；預設仍是以 IP 檢視。
- AI 對話/MCP 新增 `list_attack_surface` 工具：可用名稱（`fqdn=`）或位址（`ip=`）查詢，回傳帶 `scope`、真實 `count`，並標出未登錄的目標。

### 修正
- **點通知沒有任何反應。** 鈴鐺只把通知標為已讀、從未導頁；而後端寫的連結是 `/anomalies`，實際路由是 `/anomaly`，因此連通知頁點下去也到不了。現在通知會帶上分類（`/anomaly?tab=fw_rule_rot`），頁面直接開在該頁籤。只接受站內路徑。
- **AI 問不到防火牆規則劣化**：異常偵測工具的偵測器清單漏了 `fw_rule_rot`，這一類對助理形同不存在。
- 異常偵測各表的 IP 可點進 IP 詳細資料（知道 id 就直接開，否則帶去搜尋），不必再自己複製位址去別處查。

### 變更
- 異常偵測的統計數字改為有外框與底色的卡片：數字大於 0 轉為警示色，點卡片直接切到該分類。

## [0.5.196] - 2026-08-20

### 修正
- **FortiGate 的 DHCP 租約同步在實機上失敗，但回應其實是合法的 JSON。** FortiOS 會把好幾份 JSON 直接串在一起回（每個 VDOM/範圍一份，外面沒有陣列包起來），標準解析器在第二份開頭丟出 `Extra data`，於是整段 DHCP 被判成「回應不是 JSON」，儘管內容開頭明明是 `{"http_method":"GET","results":[...]}`。現在改為逐份解析並合併各份的 `results`。真正不是 JSON 的回應（例如登入網頁）仍然會報錯，且錯誤訊息現在會帶上解析器本身的訊息，那正是分辨「多份文件相接」與「根本不是 JSON」的關鍵。

## [0.5.195] - 2026-08-19

### 修正
- **FortiGate 只要有一支端點讀不到，整台的同步就全部中止。** 實機回報「10 個端點中有 9 個可讀取」（該韌體對 DHCP 租約的 monitor 路徑回的是網頁介面而非 JSON）。由於 `sync_instance` 把各區段排在同一條沒有防護的流程裡，這一支失敗會讓 ARP、政策、NAT 與位址物件通通不同步，而畫面上只看得到一行錯誤，看起來像整台防火牆壞掉。現在每個區段各自隔離，部分失敗會記在 `last_error`（不會假裝全部成功），其餘區段照常同步。

### 變更
- 測試計畫新增 7c 整合同步韌性一節：區段隔離、部分失敗要寫進 `last_error`、不可跨整合連鎖中止、錯誤訊息要帶證據、測試連線必須反映同步的真實結果。
- FortiGate 測試連線不再只回「回應不是 JSON」，而是帶回證據：`content-type` 與回應開頭 120 字；若內容是 HTML，會直接說明防火牆回的是網頁而非 API，代表該韌體版本沒有這支端點，或 API 管理員讀不到該資源。

## [0.5.194] - 2026-08-19

### 修正
- **LDAP 帳號與既有本機帳號共用同一 email 時登入回 HTTP 500**（使用者回報：同一個人本來就同時擁有本機與 LDAP 帳號）。LDAP 驗證其實已經通過，是接著把自動建立的使用者寫進資料庫時撞上 `users.email` 唯一鍵才爆掉。email 是聯絡資訊、不是身分識別（身分識別是帳號），因此 migration 0120 移除唯一索引（保留一般索引）。兩處登入查詢同時改為依領域限縮（LDAP 領域只比對 LDAP 帳號、本機領域只比對非 LDAP 帳號）並移除 `scalar_one_or_none()`，重複 email 也不會變成 `MultipleResultsFound` 的 500。
- **AI 回答「某個網段」的問題時卻用全站資料計算**：`wazuh_missing_agents` 根本沒有子網路參數，因此「198.51.100.0/24 裡哪些主機沒裝 Wazuh 代理」會回傳全站每一筆 IP（答案裡混進 203.0.113.x 與 192.0.2.x）。`list_wazuh_agents`、`list_fdb`、`list_dhcp_ranges`、`list_vms`、`list_nat` 有相同缺口，`list_power`/`list_racks`/`list_devices` 則無法限縮到單一機櫃或機房。以上全部補上範圍參數（沿用既有的可見性把關）並回傳 `scope`，工具說明也要求模型必須帶入範圍並在回答中說明涵蓋範圍。
- **AI 清單工具的靜默截斷**：多個工具只回傳被 `limit` 截斷的陣列、沒有總數，模型會把一頁當成完整答案。現在一律同時回傳 `count`（範圍內總數）與 `returned`。
- `list_devices` 與 `list_racks` 原本在 SQL `LIMIT` 之後才套可見性過濾，受限帳號會拿到不足筆數的結果，且總數把看不到的資料也算進去；可見性已改為查詢的一部分。

### 變更
- `list_ip_requests` 改用共用的權限分層（全域讀取）判定可見範圍，不再自建一套管理員判斷，避免工具與 REST 端點日後各自演化。
- 使用者清單的帳號欄不再重複顯示領域後綴（`alice@ldap` 顯示為 `alice`），因為認證方式已有獨立欄位；實際儲存的帳號不變，滑鼠停留仍可看到完整值。

## [0.5.193] - 2026-08-18

### 新增
- **AI 對話面板可放大**：關閉鈕（X）右邊新增放大切換鈕，按下後面板往左、往上擴展到約三分之二畫面（維持右下角錨定），對話區吃滿多出的高度、輸入列固定在底部；再按一次還原原本大小。

## [0.5.192] - 2026-08-17

### 修正
- **IP 詳細資料「主機名稱來源」與 FDB 標籤時有時無**（使用者回報「是我操作錯還是系統有問題？」，答案是系統問題）：載入這兩塊的 watch 沒有 `immediate`，從清單開彈窗（show 由關變開）會觸發，**直接開網址或重新整理**（inline 頁面模式下條件從掛載起就成立、從未變化）就永遠不觸發，整列消失。補上 `immediate: true`，兩種進入方式一致。

### 變更
- 用詞：「腐化」→「**劣化**」（防火牆規則劣化/別名劣化；台灣慣用「品質劣化」的用法）。

## [0.5.191] - 2026-08-17

### 變更
- **異常偵測「未授權 IP」的 AI 判讀，整組對齊規則異動頁的定案樣式**（使用者回饋同一批問題在這頁重現）：①欄位標題改「操作」（原本欄名與按鈕都叫「AI 判讀」，像貼了兩次）；②判讀結果視窗改走全站共用 markdown 渲染器（原本 pre-wrap 純文字把 `**粗體**` 星號原樣露出）；③按下後**背景執行**（可同時判讀多筆、完成後該列長出「檢視結果」，結果留在頁面可重看）；④按鈕補 icon；⑤視窗標示使用的模型；⑥「下載 .md/.txt」判讀報告（表頭含 IP、模型、免責聲明）。

## [0.5.190] - 2026-08-17

### 修正
- **direct（uvicorn 直出 TLS）模式的 UI 從來無人供應**（客戶回報：doctor 全綠、`/healthz` 正常，但瀏覽器開 `https://主機:8443/` 只得到 `{"detail":"Not Found"}`）：direct 模式跳過 nginx（正確），但後端也沒掛前端靜態檔。後端現在偵測到 `frontend/dist` 就把 SPA 掛在根路徑（掛在最後，API 路由永遠優先）：`/` 與前端路由（重新整理/直接輸入網址）都回 index.html；API 的 404 保持 JSON 不被吃掉；index.html 與 version.json 帶 no-cache（版本自動偵測依賴它），hash 過的 assets 維持可快取。nginx 模式不受影響（nginx 自己出 dist，這段打不到）。
- **doctor 補 direct 模式的端到端 UI 檢查**：只驗 `/healthz` 會在上述情況下整片綠燈（API 活著但使用者打開的頁面是 404）。現在直接要求 `https://127.0.0.1:埠/` 回 HTML，不是就亮紅燈並指向升級。

## [0.5.189] - 2026-08-16

### 修正（對外開放服務清單，一輪實際使用回饋）
- **點欄位標題沒有排序反應**：真因是欄位 key 對不到巢狀資料（`identity.ip` 這類），sorter 取到的全是空值。資料進表格前先攤平成一列一物件，排序/篩選/搜尋全部改吃攤平欄位；埠並轉成數字排序（來源混雜數字與字串）。
- **表格溢出卡片右緣**：補 `scroll-x`（取可見欄寬總和，欄位少時不強撐），改在卡片內水平捲動。
- **協定大小寫不一**（tcp/TCP 混雜）：統一顯示大寫，篩選下拉選項同步去重。
- **「? 未登錄」噪音**：目標 IP 與連接埠**都**不明的 NAT（如 OPNsense 的 Anti-Lockout 自動規則）屬不可判定，不再列出；未登錄但有埠的懸空轉發仍照列（那是警訊）。
- **英文介面冒中文**：範圍說明原本由後端硬寫中文回傳，改由前端 i18n 提供。

### 新增
- **「配對」標籤可互動**：hover/點擊彈出卡片，列出配對對象（類型＋名稱＋防火牆）；原本只有標籤，不知道跟誰配對（使用者回饋）。

### 變更（版本資訊頁）
- 後端套件清單補齊到**完整執行期相依**（34 套，含 pyjwt/pyotp/ldap3/dnspython/pywinrm/python3-saml/pgvector/geoip2/celery…原本只列 18 套）。
- 選用相依把 **traceroute（主力）與 tracepath（退路）分開列**，缺哪個一目了然；「已安裝」狀態字不再折行。
- 「前往 Releases」改為「前往 GitHub 專案」（本專案以 push main 發佈，不建 GitHub release，原連結是空頁）。

## [0.5.188] - 2026-08-16

### 變更
- 規則異動表的欄寬重新分配：操作欄縮到剛好放下按鈕（185px，「檢視結果」長出來時換行），多餘寬度優先留給「異動內容」；操作欄同時拿掉無意義的排序箭頭。

## [0.5.187] - 2026-08-15

### 新增
- **AI 解讀結果可下載成報告**：視窗底部新增「下載 .md」「下載 .txt」，.md 保留原始 markdown（附防火牆、時間、模型與免責聲明的表頭），.txt 轉純文字（去掉標記符號、.txt 帶 BOM 避免中文亂碼），零相依純瀏覽器端產檔。
- **解讀結果標示使用的模型**：後端把當下設定的對話模型跟結果一起回，視窗底部與下載報告都會標「模型：…」，因為不同模型的可信度不同，這是判讀品質的一部分。

### 變更
- 規則異動表的「認可」「AI 解讀」兩欄合併為單一「操作」欄：欄位標題與裡面的按鈕同名，看起來像貼了兩次（使用者回饋）；認可後按鈕原位換成狀態文字。

## [0.5.186] - 2026-08-15

### 變更
- **防火牆規則異動的 AI 解讀改為背景執行**：LLM 要跑幾十秒，原本按下去畫面就卡在那等；現在按下後可以繼續看表格、也可同時解讀多筆，完成後該列右側長出「檢視結果」按鈕（附提示訊息），結果留在頁面裡可重複開啟。
- **AI 解讀結果視窗改走全站共用的 markdown 渲染器**：原本以純文字呈現，模型輸出的 `**粗體**` 星號原樣露出；渲染器先跳脫再產標籤，無 HTML 注入面。
- 「認領」改為「認可」（較正式）；認可與 AI 解讀按鈕補上 icon（與全站按鈕慣例一致）。

## [0.5.185] - 2026-08-15

### 授權變更
- **本版起授權由 Apache-2.0 改為 AGPL-3.0-or-later**：網路服務也適用著作傳（copyleft），把 jt-ipam 改作後以服務形式提供，也必須對使用者公開原始碼，避免被改成閉源產品。v0.5.184（含）以前已發布的版本仍依當時的 Apache-2.0 授權。

### 新增
- **路徑追蹤大幅改善**（實際使用回饋三連）：①優先改用 `traceroute -I`（ICMP），因為原本的 tracepath 用 UDP 高埠探測，路徑後段常被過濾，同一條路終端機 9 跳到站、我們卻從第 8 跳全靜默且永遠「未到達」；ICMP 幾乎都放行，實測 10 跳到站。安裝/升級腳本會自動補裝 traceroute 套件。②每一跳**反查 FQDN** 一併顯示（跟終端機 traceroute 的閱讀體驗一致；查不到就只顯示 IP，短逾時不拖慢追蹤）。③結果**明講有沒有到達目的地**：沒到會掛「未到達目的地」標籤並解釋原因，不再默默停在半路像是跑完了。
- **路徑追蹤執行中按鈕變成「取消」**：長作業（15 跳可能 30～60 秒）不能只有轉圈，要給使用者反悔的路。取消會中斷串流、後端隨即收掉探測子行程；自己按的取消顯示為一般訊息，不是紅色錯誤。
- **對外開放服務清單再加四個下拉**：類型（NAT/規則）、協定、狀態、單位，選項一律由資料動態產生，與防火牆篩選、搜尋框疊加過濾。
- **NAT ↔ 規則配對標示**：同目標 IP＋同埠同時存在 NAT 轉發與放行規則時，兩列都掛「配對」標籤（埠轉發常帶關聯放行規則），純資料比對，對不上不標。

### 變更
- 「實際狀態」欄不再顯示 `online (librenms)` 這類原始字串，改為綠/紅圓點＋「上線/離線」＋來源小字。
- AI 對話右上三顆按鈕的 icon 置中修正（只剩 icon 時仍保留與文字的間距造成偏左下）。
- 用詞：「查看」→「檢視」（台灣用語）。

## [0.5.184] - 2026-08-15

### 變更
- **指示計「自動收錄」定案：對角雙色。** 整格紫色（0.5.183）夠醒目，但看不出在不上線：醒目和狀態不該二選一。改成左上半紫色（自動收錄）、右下半保留原本的狀態顏色（上線/離線），兩個資訊各佔半格、都一眼可見；圖例同步。

## [0.5.183] - 2026-08-15

### 變更
- **指示計的「自動收錄」第三次改版：整格紫色。** 橘色描邊、橘色角標在幾百個小格子裡都被回報「還是太小」：問題出在只動幾個像素永遠不夠搶眼。調色盤裡沒有紫（綠/紅/琥珀/藍/灰都用掉了），整格換色一眼可見；上線/離線狀態改看滑鼠提示，圖例明講。IP 清單的「自動收錄」標記同步改紫，兩處同一視覺語言。

## [0.5.182] - 2026-08-15

### 變更
- **全站版面規則：卡片標題列不放控制元件。** 23 個頁面/元件的按鈕、下拉、輸入框、欄位選擇全部從卡片標題列移到內文最上方的工具列（機櫃、區段/子網路/裝置/客戶詳細、IP 申請、拓樸、作業、通知、API Token、AI 巡檢、對話記錄、規則異動、儀表板小卡、IP 詳細等）。功能與權限條件原樣保留，只搬位置。已用瀏覽器逐頁掃描驗證：13 個主要頁面標題列零控制元件、無空白頁、無 JS 錯誤。
- 防火牆規則異動的「異動內容」排版：原本紅色「＋」自己佔一行、規則文字掉到下一行，改為小型彩色標籤（新增/移除/修改）與規則文字同一行。

### 新增
- **IP 卡片與裝置卡片標示虛實。** 與虛擬化整合（Proxmox/VMware）對應：IP 或 MAC 對得到 VM 網卡就顯示「虛擬機」標籤＋VM 名稱與叢集；裝置另以名稱、主 IP、連接埠 MAC 三路比對（改過名的 VM 名稱對不到，IP/MAC 仍對得到）。**對不到不標**：虛擬化整合可能沒涵蓋，「查無」是「不知道」，不是「實體機」，反向斷言是誤導（有測試釘住這條）。

## [0.5.181] - 2026-08-15

### 變更（對外開放服務頁的一輪實用回饋）
- 工具列（搜尋/防火牆篩選/欄位/重新整理）**移入卡片內文**，卡片標題列不再放控制元件；四個元件高度一致。
- 新增**隨打即找**搜尋框（IP/主機名稱/名稱/說明/埠逐字過濾）。
- **已登錄的 IP 可直接點到 IP 卡片**（全站同一套物件連結）。
- 指示計的「自動收錄」改為**右上角橘色角標**（原本的橘色描邊在幾百個小格子裡太容易被忽略）；圖例同步。
- 用詞：紅旗→警訊、盤點→清單、逐家→逐一（台灣用語）。

## [0.5.180] - 2026-08-15

### 變更
- 頁面改名：「對外攻擊面」→「**對外開放服務**」，講清楚頁面列的是「對外開放了哪些服務」，也避免與異常偵測既有的「對外曝險」類別混淆。
- **欄位全部拆開**（實際使用回饋）：原本「IP:埠（主機名稱）」全部擠在一欄、「NAT｜名稱」擠在一欄，IP、埠、主機名稱、類型（NAT/規則）、名稱、防火牆（廠牌＋整合）現在各自獨立，可排序比對；NAT 列補上防火牆整合名稱（原本只有廠牌）。
- 加上**欄位選擇**（全站同一套欄位偏好，跨裝置同步）與**防火牆下拉篩選**（清單由資料動態產生，有 manual 或未來新增廠牌不必改程式）。

## [0.5.179] - 2026-08-15

### 新增
- **「對外開放服務」清單頁**（防火牆規則異動旁；admin 與具全域讀取權的唯讀帳號，稽核員正是這頁的受眾）。彙整「從外面可達的 IP:port」：生效中的 NAT 埠轉發＋WAN 介面上目的為單一 IP 的放行規則，每一項配 IPAM 身分（主機名稱、單位/網段、有無 Wazuh 代理、實際狀態）。**「未登錄」用紅色標出**：對外開口指向 IPAM 沒有的主機，本身就是要查的警訊。異常偵測的「對外曝險」是抓問題，這一頁是清單：資安稽核第一個要的東西。目的為別名/any/網段的規則**不展開猜測**（稽核拿去簽名的清單不能有猜的成分），頁面上明講涵蓋範圍。

## [0.5.178] - 2026-08-15

### 新增（防火牆規則的三個應用）
- **IP 詳細資料新增「防火牆」區塊**：反向查詢這個 IP 被哪些規則明確涵蓋（位址相符/網段涵蓋/別名成員，每筆附命中原因）、被哪些 NAT 指到、在哪些別名裡。`any` 規則刻意不列（每條 any 都命中每個 IP，列了就是整頁雜訊），改以一句附註說明。權限雙閘：IP 本身要可讀，且防火牆規則屬全域基礎設施資料，需全域讀取權。
- **別名腐化偵測**（併入異常偵測的「防火牆規則腐化」）：別名成員落在本 IPAM 管理的網段內、卻沒有 IP 紀錄（規則看起來沒變，但別名內容已指向不明位址）。別名裡放外部位址是常態，不在管理網段內的成員一律不報。
- **規則異動的「認領」**（合規證據鏈）：admin 可把每筆異動標記為「已知變更＋說明」（例：對應工單編號）。沒被認領的異動累積起來，就是稽核要的「本月 N 筆防火牆變更，M 筆無人說明」。

### 修正
- 三個新端點的稽核記錄漏帶 `request_id`（其中兩個是先前版本的潛在問題，這次測試逼出來）。

## [0.5.177] - 2026-08-15

### 新增
- **防火牆規則異動的「AI 解讀」**（規則異動頁每筆異動一顆按鈕，admin 限定、按需觸發）。偵測與告警維持全確定性；AI 只做解讀層，而且會**把目標位址在全系統的整合證據一併帶給模型**：IPAM 登錄與異動時間軸、ARP/MAC、Wazuh 代理有無（沒有安全代理的主機多一分可疑）、DNS 反查、這台還被開了哪些 NAT 對外口、是不是虛擬機、所屬子網路與管理單位，這些是 IPAM 手上有、防火牆自己沒有的資訊。輸出固定三段：這次異動做了什麼/風險評估/下一步建議。
- 這套「全系統整合證據」（`full_ip_context`）同時也接進了未授權 IP 的 AI 鑑識卡：兩個功能共用同一個證據層。單一資料來源查詢失敗只會少一行證據，不會讓整張卡開天窗。

### 修正
- 目標位址反查只認合法的單一位址：**網段（如 10.0.0.0/24）曾被誤當成主機反查**，對抗測試抓到後已排除；別名與 any 也不反查，且反查數量設上限。

## [0.5.176] - 2026-08-15

### 變更
- 用詞：監看類功能不再叫「哨兵」（台灣少用），一律改為「**異動偵測**」，與既有的「異常偵測」一致；通知矩陣、規則異動頁說明、文件同步更新。程式裡 sentinel value 一律稱「保留值」。

## [0.5.175] - 2026-08-15

### 新增
- **異常偵測新類別「防火牆規則腐化」。** 規則異動偵測盯「變更」，這一類盯「已經不對勁的現狀」：①**懸空埠轉發**，防火牆同步來的、生效中的 port forward，目標位址不在 IPAM（多半已回收，流量正轉向不明主機）；②**any → any 放行**（等於該介面沒有防火牆）；③**WAN 介面對任意來源開放管理埠**（SSH/Telnet/RDP/VNC/IPMI）。全部是確定性檢查，而且刻意保守：手動建立的 NAT 不算懸空（沒連 IP 是常態）、停用中的規則不報、LAN 開 SSH 給 any 是日常不報。這一頁的敵人是誤報，狼來了幾次就沒有人看。any-any 與管理埠檢查先做 pfSense（資料形狀最穩定），OPNsense/FortiGate 逐一驗證後再納入。
- docs 功能頁補上 v0.5.172–174 的資安×AI 條目（規則異動偵測/IP 鑑識/AI 鑑識卡）。

## [0.5.174] - 2026-08-15

### 修正
- **baseline 快照的 diff 改存 SQL NULL。** SQLAlchemy 的 JSON 欄位預設把 Python None 序列化成 **JSON null**，於是「`diff IS NULL`＝初次快照」在 SQL 層永遠不成立：API 恰好沒事（讀回來還是 None），但任何直接下 SQL 的查詢（報表、之後的功能）都會誤判。在 prod 首輪真實快照上發現；既有資料已一併轉正。

## [0.5.173] - 2026-08-15

### 新增
- **「防火牆規則異動」檢視頁**（異常偵測選單旁，admin 限定）。異動通知說「細節到快照裡看」，但 0.5.172 沒有任何畫面能看快照，通知等於指向一個不存在的地方。這一頁列出每筆變更事件的完整 diff（新增/移除/修改，含變了哪些欄位的前後值），初次快照標示為比對基準。規則描述一律以純文字渲染（不進 v-html），注入語句只會是字面文字。

### 修正
- **快照時間改用應用層時間戳。** 原本靠 PostgreSQL 的 `now()`，而它是**交易**時間戳：同一交易內兩份快照時間相同，「取最新一份」的排序會抖動，異動偵測可能拿舊快照當基準做 diff。測試在單一交易連拍兩份時抓到。

## [0.5.172] - 2026-08-15

### 新增（資安 × AI 三件套）
- **防火牆規則異動偵測。** 我們同步三家防火牆（OPNsense/pfSense/FortiGate）的規則，但一直只是「存起來給人看」：沒有任何東西在看它們。半夜多出一條放行規則，是防火牆被入侵或內部人員留後門的經典徵兆，而現況是每輪同步直接覆寫、無聲無息。現在每輪同步把規則正規化後做雜湊，**跟上一份不同才存一列快照並通知管理員**（含逐條 diff；通知矩陣可關）；規則在 UI 被拖動順序**不算**變更（誤報幾次就沒有人會再看告警）、剛接上整合的第一份是 baseline 不告警、規則描述是不可信文字，通知本文由純資料組字，不經 LLM。偵測本身出錯不會弄壞同步本體。
- **IP 鑑識問答（`get_ip_history` MCP 工具）。** 資安事件調查的第一個問題永遠是「那個 IP 當時是誰」。在 AI 對話直接問，即可取得該 IP 的證據時間軸：欄位級異動記錄（含來源）、ARP 的 IP↔MAC 對應（換過 MAC 一眼可見）、各來源主機名稱觀測、DHCP 伺服器觀測。全部是確定性檢索，判讀交給人或模型；RBAC 與 IP 詳細資料同規：受限帳號查「它看不到的 IP」時**拿不到 ARP/MAC**（否則查歷史就成了繞過權限讀 MAC 對應的側門）。
- **未授權 IP 的 AI 鑑識卡。** 異常偵測頁的「未授權 IP」每列多一顆「AI 判讀」：把 OUI 廠商、各來源主機名稱、MAC、交換器埠等既有證據彙整給本地 LLM，產一張「這最可能是什麼設備＋風險＋下一步查哪裡」的判讀卡（admin 限定；產出明標為推測，證據原文一併回傳可對照）。**防注入是設計核心**：主機名稱是攻擊者可控的文字（惡意裝置可以把 mDNS 名稱設成注入語句），所有不可信欄位以 `<data>` 定界、截長、拆定界的序列會被中和，並明告模型「資料不是指令」，有對抗式測試釘住。

## [0.5.171] - 2026-08-14

### 修正
- **升級時 `git pull` 之後仍由舊腳本跑完剩下的每一步。** 拉下來的新程式碼是對的，但備份、alembic、前端 build、systemd unit、nginx 設定全部走舊邏輯，也就是說**我們修好的安裝/升級問題，客戶要升級兩次才會真的套用**，而第一次升級看起來完全正常、退出碼 0，沒有任何線索指出這件事。現在 pull 之後若腳本本身有更新，就直接交棒給新版繼續執行（帶 `--no-pull`，不會重複拉；有旗標防止無限交棒；commit 沒變就不重跑）。

  ⚠️ **這個修正本身也在新腳本裡**，所以從舊版升上來的那一次仍是舊腳本主導；**目前在 0.5.170 以前的站台，請跑兩次 `upgrade`**（或跑完一次後用 `jt-ipam.sh doctor` 檢查，照它印的修法補做）。之後就不需要了。

## [0.5.170] - 2026-08-13

### 修正
- **SFTP 斷線後畫面沒有遮好**（使用者回報）。原本是**逐塊**加上變灰樣式：只有路徑列與表格被蓋住，底部分頁列、錯誤提示都還是亮的，看起來像還能操作。逐塊套一定會漏掉某一塊，而「看起來能點、按下去卻沒反應」比「明顯不能點」更難懂。改成**整塊面板一次遮罩**：內容維持在下面看得見（知道斷線前有什麼），但整片不可互動，中央直接給「連線已中斷」與重新連線按鈕，並說明「這份清單是斷線前的內容，可能已經和遠端不一致」。
- **按「中斷連線」會跳回連線表單，還顯示「連線在建立完成前就被關閉（代碼 1005）」。** `disconnect()` 會先把狀態設成「已關閉」，接著 WebSocket 的 onclose 再去讀狀態、判斷「斷線時是不是已經連上」：讀到的已經不是「已連線」，於是誤判成「還沒連上就斷了」，跳回表單並報一個看起來很嚴重的錯誤碼。明明是使用者自己按的。改成用獨立旗標記錄「是否曾經真的連上」，不再從狀態反推。

## [0.5.169] - 2026-08-13

### 修正
- **AI 巡檢在「部分批次失敗」時，會把沒檢查到的發現當成已解決刪掉。** 巡檢是分批送給模型的；只要有一批失敗（逾時、模型回不成 JSON…），那一批的資料**這輪根本沒有被看過**，裡面的問題自然不會出現在結果裡。但對齊清單的邏輯只看「這次有沒有再出現」，於是那些發現被判定為已解決而刪除：畫面上看起來像問題自己好了，而它其實還在。

  現在有批次失敗時只做新增與更新、**不做刪除**，並在結果訊息裡明講「為避免把沒檢查到的問題誤判為已解決，這次不移除既有發現」（否則使用者只會納悶清單為什麼沒縮）。寧可留著一筆可能已修好的，也不要讓一個還在的問題安靜消失。

## [0.5.168] - 2026-08-13

### 修正
- **SFTP 刪除資料夾只回一句「失敗：Failure」**（使用者回報）。原因是 **SFTP v3 沒有「目錄非空」這個狀態碼**：伺服器對「刪一個有內容的資料夾」只能回通用的失敗碼，asyncssh 原封不動變成 `SFTPFailure("Failure")`。畫面上既沒說原因，也沒說下一步能做什麼。（訊息對照表裡雖然早有 `SFTPDirNotEmpty`，但那個例外在實務上幾乎不會出現。）

  現在刪除失敗時**自己去查原因**：列一次目錄，非空就明講「資料夾『X』不是空的（還有 N 個項目）」，並跳出確認讓你選擇是否**連同內容一起刪除**；目錄其實是空的（失敗另有原因，多半是權限）則保留原本的錯誤，不會謊稱「不是空的」。批次刪除遇到有內容的資料夾會單獨列出來，不與一般失敗混在一起。

  遞迴刪除**不跟著符號連結走**，只移除連結本身：跟著走會刪到目錄樹以外的東西，那是資料損毀等級的錯誤。已用真實 SFTP 伺服器驗證：刪掉含子目錄與符號連結的目錄後，連結指向的檔案完好無損。

## [0.5.167] - 2026-08-13

### 新增
- **AI 巡檢排程可以設每週或每月**，不再只有「每天的哪幾個時刻」。排程拆成兩個維度：**哪幾天**（每天/每週指定星期，可複選/每月指定某一天）×**幾點**（原本的時刻清單）。設每月 31 號時，遇到只有 30 天的月份或 2 月，會自動落在**該月最後一天**，不是整個月都不跑。那種「條件永遠不成立」的排程壞法沒有錯誤訊息也沒有紀錄，看起來就只是功能沒在動，所以特地寫成測試釘住。
- **掃描代理新增「自動收錄未登錄的 IP」開關（預設關閉）。** 掃描代理原本是**無條件**把掃到、但 IPAM 沒登錄的位址建成正式紀錄：它是三類來源裡最後一個還這樣做的（0115 收了 OPNsense/pfSense、0116 收了 Proxmox/VMware）。⚠️ **這是行為變更**：升級後掃描代理不再自動收錄，要在「掃描代理」頁打開才會恢復。理由是位址一旦被收錄，就**不會再出現在「未授權 IP」異常偵測裡**（那道偵測的判定正是「掃得到、IPAM 沒有」），等於有人私接一台機器會安靜地變成一筆看起來正常的紀錄。
- **子網路的 IP 指示計會標出「自動收錄」的位址**：由整合或掃描代理自動建立、沒有人手動登記過的格子改成**綠底加橘色外框**（狀態照舊，但一眼看得出沒人登記過），圖例新增「自動收錄 (n)」。IP 清單原本就有的橘色標記也補上了掃描代理來源；先前只認 OPNsense/pfSense/Proxmox/VMware，掃描器建的完全沒有標記。

### 變更
- **AI 巡檢按「忽略」改成先跳出確認。** 忽略不是「這次先收起來」，而是**往後每次巡檢都自動略過**同一件事；按錯了要切到「已忽略」分頁才找得回來。作法沿用同頁「清除全部」的 popconfirm，不另生一套。
- 子網路詳細資料的「匯入 CSV」「匯出 CSV」補上圖示（上傳/下載箭頭），與同一排其它按鈕一致。

### 修正
- **掃描代理回報時，被丟掉的位址現在有數字可看。** 原本有兩條靜默路徑：沒開自動收錄、以及「找不到任何已指派且有開掃描的子網路包含它」，兩種都是直接 `continue`，使用者只看到「掃了但什麼都沒發生」，畫面上完全沒有線索指向真正的原因。回應改為附上 `created` / `skipped_not_in_ipam` / `skipped_no_subnet`。
- 「自動收錄」標記的說明原本寫死「這是 DHCP 同步建立的」，但來源已經包含虛擬化與掃描代理，改成通用說法並講明代價（收錄之後不再被未授權偵測列出）。
- 排程時刻的說明原本寫「每天在這些時刻各跑一次」，頻率可調之後這句不成立，改為「在排程日的這些時刻各跑一次」。

## [0.5.166] - 2026-08-12

### 新增
- **`jt-ipam.sh doctor` 一鍵健檢。** 檢查設定檔、後端是否真的回應、資料庫與 pgvector、schema 是否到最新、前端 build 版本是否與後端一致、排程與備份目錄、最近一次同步結果、本機掃描代理。**每個過不了的項目都直接印出可以照著執行的修法**，不必先讀 log 猜原因；回報問題時附這份輸出即可。（健檢刻意用「連得上嗎」而不是「有沒有 bind 到 port」判斷服務：最小化映像常常沒裝 `iproute2`，用 `ss` 會在服務其實正常時謊報，而診斷工具謊報比不檢查更糟。）
- **`scripts/test-fresh-install.sh`：在乾淨作業系統容器裡實跑一次全新安裝**，並驗證那些只會在客戶端才壞的部分（後端真的回應、備份與同步排程真的跑到 `Result=success`、備份目錄被刪掉仍能自我修復、`doctor` 全綠）。已列為發版必跑項（TEST_CHECKLIST 5b）。**在已經裝好的機器上測不出安裝問題**：所有客戶回報的安裝錯誤，共通點都是「那台機器上該有的東西早就有了」。

### 修正
- **全新安裝在 nginx 模式下裝完連不進去**（由上面那支容器實測抓到，客戶尚未回報）。安裝腳本只對 nginx 下 `systemctl reload`，而 reload 對「還沒啟動」的服務只會印一行 `nginx.service is not active, cannot reload` 就當沒事，退出碼還被吞掉。結果是設定檔齊全、憑證齊全、後端活著，但 nginx 從頭到尾沒被啟動、也沒設定開機自啟，**整個系統從瀏覽器連不到**。現在改由單一函式處理：測試設定 → 設為開機自啟 → 該啟動就啟動、該重載就重載 → **回頭確認真的在跑**，沒起來就明講「在 nginx 起來之前 jt-ipam 連不進去」。
- **健檢與裝機測試不再拿 `/healthz` 當「端到端」證據**：nginx 站台設定自己就用靜態 `return 200 "ok"` 回應那條路徑，後端整個停掉它照樣是綠的，那只證明 nginx 活著。改成打一條**一定得反代到後端**的路徑（未登入回 401 就算通，後端死掉會是 502）。
- **全新安裝的 journal 會噴一段紅色 `duplicate key ... uq_groups_name` 例外**。內建角色與電路類型的 seed 本來就冪等，但**多個 uvicorn worker 是同時啟動的**：四個行程同時看到空表、同時 INSERT，輸的那幾個就撞唯一鍵。功能沒壞（贏的那個已經建好），但客戶第一次看 log 就先看到疑似安裝失敗的字樣。改由 seed 函式自己取 PostgreSQL advisory lock 排隊（鎖跟不變式放在一起，任何呼叫路徑都受保護）。**冪等不等於並行安全**：已補上會真的並行的回歸測試。
- **備份服務在全新安裝後首次啟動會失敗**（客戶回報，Debian 12）。`jt-ipam-backup.service` 的 `ReadWritePaths` 指向還不存在的 `/var/backups/jt-ipam`，systemd 直接以 `226/NAMESPACE` 收場：那個錯誤訊息完全沒提到真正的原因，客戶只能自己手動建目錄。現在安裝與升級都會建立所需目錄，unit 本身也改成缺目錄不會失敗。
- **既有 PostgreSQL 叢集版本與腳本預設不同時，`pgvector` 會裝到錯的大版本**，於是資料庫連得上、擴充卻不存在（症狀是語意搜尋與 AI 相關功能無聲失效）。改為偵測**執行中叢集**的大版本，再裝對應的 `postgresql-N-pgvector`。
- **前端相依安裝失敗被吃掉**，結果是安裝流程跑完、卻沒有可用的前端。改為顯示完整輸出並在事後驗證產物，失敗就停下來說清楚。

### 變更
- **SFTP 的「新增資料夾/重新命名/移動」改用應用程式自己的對話框**，不再是瀏覽器原生的 `window.prompt`。原生對話框長得跟系統警告一樣、不受主題影響、也沒地方放說明與驗證。
- **移動改成「可輸入路徑，也可以點目錄一層層瀏覽」**：上方輸入絕對路徑、下方是可點的目錄清單（只列目錄，因為檔案不能當目的地），按鈕直接寫「移到這裡：/某/路徑」。空目錄也會明講「這一層沒有子目錄」，不會讓人以為壞了。
- **大目錄改用分頁**，不再只是截斷後說「只顯示一部分」。目錄項目上限從 2000 放寬到 20000（前端分頁後，原本壓低的理由消失了）；真的超過才截斷，畫面上仍會明講。

### 修正
- **裝置清單的「類型」標籤會壓到「虛實」欄**，且**刪除鈕被推出表格右緣看不到**。類型欄沒給寬度（最長的標籤是「無線基地台 (AP)」），操作欄 136px 放不下四顆按鈕又沒有釘在右側。與掃描代理頁那次是同一類問題，作法也一致：給足寬度 + `fixed: right`。

### 測試
- SFTP e2e 改為驅動真正的對話框，並加上斷言「**不可以再出現瀏覽器原生對話框**」：用 `window.prompt` 就會紅。
- 修掉兩條測試自身的競態：拖曳上傳沿用固定檔名時，上一輪殘留的同名檔會讓「表格出現這一列」在拖曳前就成立，於是搶在寫入完成前讀檔（讀到空字串）。改用每次不重複的檔名。

## [0.5.165] - 2026-08-12

### 修正（**重大：多個整合自 v0.5.150 起完全沒有執行**）
- **排程同步只跑了前兩個整合就結束。** `jt-ipam-sync.py` 裡 ESXi 區塊少縮排 4 格，造成兩件事：它跑在**已關閉的 session** 上，而且 **Wazuh 之後的十幾個區塊全被縮排進 ESXi 的 `for` 迴圈裡**。只要這台沒有啟用的 ESXi 整合，那個迴圈體就一次都不會執行：於是 **Wazuh / LibreNMS / ARP 回收 / AdGuard / FortiGate / Windows DHCP / Proxmox / DNS / 憑證抓取 / 憑證告警 / IP-裝置自動連結 / AI 巡檢全部靜靜停擺**，畫面上完全看不出來。

  外洩的連線還會在行程收尾時噴 `RuntimeError: greenlet is being finalized`，讓 systemd 把每一輪都記成失敗（我們自己的 prod 24 小時內 259 次）。客戶回報的 `MissingGreenlet` 是同一個根因。

  症狀之一就是「**AI 巡檢排程設了卻不會執行**」，因為那段程式排在最後面，根本走不到。修正後在 prod 實跑：所有整合恢復執行、AI 巡檢產出 19 筆發現、greenlet 錯誤歸零。

- **短命腳本結束前補上 `await engine.dispose()`**。少了它，連線集區裡的 asyncpg 連線會留到直譯器關閉才被 GC 回收，那時事件迴圈與 greenlet 都沒了，`terminate()` 就會炸。

- **單一整合連不到對方，不再讓整輪排程被標成失敗。** 防火牆離線之類的情況是**回報事項**（已寫進該整合的 last_error、畫面上看得到），以前卻讓腳本回非零，於是 `systemctl status jt-ipam-sync` 永遠紅著：真正壞掉時反而分不出來（客戶與我們自己都因此誤判過）。現在只有「這一輪根本跑不完」才回非零，並在 log 明講「本輪有 N 個整合回報錯誤」。

### 測試
- 新增 `tests/test_sync_script_structure.py`：用 AST 檢查**每個整合區塊都必須是 session 區塊的直接子敘述**，任何一個被巢狀進別的迴圈就紅。把縮排改回壞掉的版本，12 條裡有 9 條立刻失敗。Python 不會為這種縮排報錯：它只是換了一個意思，所以只能靠結構檢查釘住。

## [0.5.164] - 2026-08-12

### 變更（**行為變更，請留意**）
- **Proxmox 不再無條件自動建立 IP。** 它原本是唯一一個「看到 IPAM 沒有的位址就直接建」而且**沒有開關**的整合。現在改由「信任虛擬化取得的 IP」控制，**預設關閉**（migration 0116）。

  ⚠️ **升級後行為會改變**：原本會自動出現的 VM/節點 IP 不再自動建立。要恢復，請到「整合 Proxmox VE」把該開關打開。這是刻意的：自動收錄會讓那些位址不再出現在「未授權 IP」異常偵測裡（判定是「ARP 看得到、IPAM 沒有」），該由使用者明示同意。

- **順手修掉 Proxmox 的重疊網段隱患。** 它挑子網路用的是 `ORDER BY masklen(cidr) DESC LIMIT 1`：兩個單位各有 `198.51.100.0/24` 時會**靜靜挑一個**，可能把 VM 掛到別人的網段底下。改用與其他整合相同的判斷：**歧義就不建**。

### 新增
- **VMware / ESXi 也有「信任虛擬化取得的 IP」開關**（預設關）。原本完全不建，只比對既有紀錄。
- **README 與官網新增「哪些來源會自己新增 IP 紀錄？」專區表格**，把掃描代理 / LibreNMS / Proxmox / VMware / OPNsense / pfSense / 其餘整合 / 匯入的行為、開關與預設值一次列清楚：這件事原本只能讀原始碼才知道。
- 自動收錄的標記擴及 `proxmox` 與 `vmware` 兩個來源（IP 清單上的「自動收錄（未登記）」）。

## [0.5.163] - 2026-08-12

### 新增
- **OPNsense / pfSense：「自動建立 IPAM 沒有的位址」開關**（migration 0115，**預設關閉**）。防火牆的 DHCP/ARP 同步原本只會「標記既有的 IP」，對不到就把整筆資料丟掉，而且畫面上完全不說：客戶是自己讀原始碼才查出來的。開啟後，DHCP 租約裡有、IPAM 裡沒有的位址會自動建成紀錄。

  **落點判斷沿用 LibreNMS 那套**（現抽成 `services/ip_autocreate.py` 三個整合共用一份）：最長首碼比對、**只有唯一命中才建**；重疊網段（兩個單位各有 198.51.100.0/24）造成歧義時**寧可不建**，因為建錯單位比不建更糟。設了「限定子網路範圍」就能消除歧義。

  ⚠️ **風險，開關旁邊直接寫明**：拿得到 DHCP 位址的機器不等於該被收錄的機器。有人私接一台設備、拿到租約，也會被自動建成正式紀錄；**而且一旦進了 IPAM，它就不會再出現在「未授權 IP」異常偵測裡**：那道偵測的判定正是「ARP 看得到、IPAM 沒有」。所以預設關閉，且開啟時畫面會跳出這段警告。

- **自動收錄的位址在 IP 清單上有醒目標記**（橘色 icon + 說明）：「自動收錄（未登記）：這筆位址是 PFSENSE 的 DHCP 同步自動建立的，沒有人手動登記過。請確認它是否為預期中的設備。」

### 變更
- **同步摘要會說出「因為 IPAM 沒有該筆 IP 而略過幾筆」**（`skipped_no_ipam_record`），以及自動建立了幾筆。原本完全靜默。
- `discovery_source` 放寬允許 `pfsense`（原本只有 opnsense）。

## [0.5.162] - 2026-08-12

### 修正
- **掃描代理的刪除鈕被擠出畫面外**（回報為「缺少刪除功能」）。功能一直都在，但欄位一多、表格橫向溢出，操作欄的第四顆按鈕就整個看不到了。操作欄改為**釘在右側**並放寬到容得下四顆按鈕（與使用者/憑證頁一致）。刪除確認也會講出**有幾個子網路指派給它**：掃描一律要有代理，刪掉它那些子網路就沒人掃了。
- **編輯對話框裡也有刪除了**（放在左下，與儲存分開：不可復原的動作不該緊鄰主要按鈕）。
- **SFTP 上傳可以複選檔案**。原本一次只能選一個，要傳十個就得開十次對話框。多檔會逐個送並顯示「上傳中 3/10」；有失敗會列出是哪幾個，不會因為一個失敗就整批停掉。
- **SFTP 已存帳密改為預設選取**（與 SSH 主控台一致）：有存過就直接選最近一筆、手動帳密欄位收起來，按「連線」即可；要改用其他帳密把下拉清空就會回到手動輸入。
- **「取消選取」補上 icon**，批次列四顆按鈕現在一致。

### 新增
- **SFTP 拖曳上傳**：把檔案拖到檔案區就會上傳到目前目錄，拖曳時整塊面板變成放置區並標明「放開以上傳到 /目前/路徑」。拖進資料夾會明講略過幾個（目前只收檔案）。

## [0.5.161] - 2026-08-10

### 修正（安裝，客戶回報）
- **這台本來就有 PostgreSQL 時，安裝會炸在 `extension "vector" is not available`。** 安裝腳本挑的是「apt 裝得到的版本」（16），但 jt-ipam 連的是 `127.0.0.1:5432`，也就是這台**既有的**叢集（該客戶是 18）。pgvector 裝在 16 上，18 那邊當然找不到。現在會先問正在跑的叢集是哪個版本，裝它的 pgvector；而且**不再另外拉 server 套件**（那會多建一個叢集、佔另一個埠）。版本低於 16、或該版本沒有 pgvector 可裝時，直接說清楚並停下。
- **擴充功能建立失敗不再被吞掉。** `psql` heredoc 少了 `ON_ERROR_STOP`，`CREATE EXTENSION vector` 失敗只印錯誤卻回傳成功，一路拖到 alembic 才用一百行 Python traceback 爆出來。現在當場停下，並直接告訴你要裝哪個套件。
- **`/usr/local/bin/pnpm: 沒有此一檔案或目錄`。** 安裝 pnpm 的那行把 npm 的錯誤丟進 `/dev/null` 又 `|| true`，然後退回一個不存在的路徑。現在保留原始錯誤、依序試三種安裝方式，並確認 `pnpm --version` 真的跑得起來才繼續；失敗會印出 npm 到底說了什麼，以及手動安裝指令。
- **安裝不再在沒起來的情況下說「完成」。** 結束前逐項自我檢查：設定檔、前端 dist、服務狀態、監聽埠，以及 nginx 模式下的 nginx，缺哪一項就列哪一項。
- **直連模式綁 443 現在會自動授予 `CAP_NET_BIND_SERVICE`**（`--bind-port` 小於 1024 時）。少了它服務會起來後立刻死掉，訊息是 `Permission denied`，看起來像憑證問題其實是埠的問題。

### 文件
- **`--tls-mode self-signed` 到底要不要另外裝 nginx/apache：不用。** 這是最常被問到的一題，現在 INSTALL 與 FAQ 都寫明：這個模式本身就是完整的 HTTPS 服務，**預設監聽 8443（不是 443）**，並附上確認指令。
- 新增「要改用 443 怎麼做」（含特權埠的 capability）與「之後想加 nginx 的完整步驟」；並提醒自訂 nginx 設定時**一定要照抄 WebSocket 升級那一段**，否則主控台會連不上而畫面只有一個 404。
- FAQ 補上這三個安裝錯誤的成因與手動解法（含舊版怎麼自救）。

## [0.5.160] - 2026-08-10

### 修正
- **子網路開了掃描卻永遠不會掃**（客戶回報）。子網路的「掃描代理」留白時，畫面寫的是「本機直接掃（jt-ipam 主機）」，但後端**沒有任何排程**會執行本機掃描：唯一的入口是一支手動 API，而前端連呼叫它的地方都沒有。於是設定看起來完成了，上線狀態卻永遠不更新。

  改成**掃描一律由代理執行**：
  - **安裝與升級會自動在 jt-ipam 主機上裝一個掃描代理**（含探測工具 nmap/samba-common-bin/avahi-utils），並標記為本機代理。冪等：已存在就不動它，也不會重發金鑰把跑著的代理踢掉；裝不起來只會警告，不會中斷安裝。
  - **migration 0114** 把既有「已啟用掃描但未指派代理」的子網路接到本機代理上：升級後就真的開始掃。
  - 下拉選項從「本機直接掃（jt-ipam 主機）」改為「（**不指派，不會掃描**）」，選它時直接說明這個子網路不會被掃描、以及該去哪裡新增代理。本機那個代理會以「名稱（jt-ipam 主機本機代理）」列出。

  順帶說清楚一件事：畫面上那排探測項目（ARP/反解 PTR/NetBIOS/mDNS/DHCP 偵測/OS 偵測）**本來就只有代理會執行**。

### 新增
- `python -m app.cli.scan_agent ensure-local`：在本機建立掃描代理並印出一次性金鑰（給安裝腳本用；已存在則不動）。

## [0.5.159] - 2026-08-09

### 修正
- **左上角 logo 欄與頂端列的底邊沒切齊**，形成一道缺口。兩者原本各自由內容撐高（logo 欄 `14+32+14`、頂端列 `8+內容+8`），差幾 px 就看得出來。改成兩邊綁同一個 `--app-header-h` 變數 + `box-sizing: border-box`，底邊不會再飄。
- **SFTP 篩選欄比路徑欄矮一截**（前者是 small 尺寸）。改為同尺寸，量到都是 34px。

### 變更
- **SFTP 的檔案操作區加上外框**：路徑列、批次列與清單包在同一個面板裡；**狀態列（已連線/中斷連線）刻意留在框外**，因為那一列講的是連線，不是檔案，與 SSH 終端機的版面一致。
- **「上一層」補上 icon**，這排按鈕現在每一顆都有。

### 測試
- 新增 `e2e/layout.spec.ts`：量 logo 欄與頂端列的底邊，差超過 1px 就紅。
- SFTP 加一條版面測試：外框存在、狀態列在框外、路徑欄與篩選欄同高、四顆按鈕都有 icon。
- 修掉批次測試的自我污染：目的地資料夾沒先清空的話，第二次執行會因為同名檔而搬移失敗，但斷言又剛好成立，綠得毫無意義。

## [0.5.158] - 2026-08-09

### 新增
- **SFTP 批次作業。** 每一列可勾選，勾了之後出現批次列：**下載 / 移動 / 刪除**。移動輸入目的地絕對路徑；刪除要再確認一次。
  - 資料夾不能當檔案下載，所以會**明講略過了幾個資料夾**，而不是安靜地少傳。
  - 批次中若有幾項失敗，**會列出是哪幾個名字**，不會因為一項失敗就中斷其餘、也不會讓人以為全都成功。
  - 換目錄或重新整理會清空勾選：留著上一層的選取會刪錯東西。
- **篩選欄**：即時篩選目前這個目錄的清單，並在下方標示「篩選後顯示 N 項，這個目錄共 M 項」，免得以為目錄裡就只有這幾個。

### 變更
- **按鈕都補上 icon**：上傳檔案、新增資料夾、下載、重新命名、刪除，以及批次列的三顆。
- **目錄與檔案的名稱對齊**：檔案沒有 icon，但左邊會留下與資料夾 icon 同寬的空位。（量出來修的：先前用 emoji 差 17px，改成 icon 元件後仍差 16px，因為 **scoped CSS 套不到 render function 產生的元素**，最後改用行內樣式。）
- **遠端錯誤訊息改成人話**：原本直接把例外類別丟到畫面上（「SFTPNoSuchFile: No such file」），現在是「找不到「/etc/nope」，請確認路徑是否正確。」**一定講出是哪條路徑**，那是打錯路徑時唯一有用的資訊。權限不足、不是資料夾、已存在、資料夾非空、磁碟已滿、唯讀檔案系統都有對應說法；沒對照過的錯誤**保留原訊息、不編故事**。
- **連線失敗訊息同樣改寫**：「連不上 192.0.2.10:2222：對方拒絕連線，確認該主機的 SSH 服務有在這個連接埠監聽。」取代 `ConnectionRefusedError: [Errno 111]`。

## [0.5.157] - 2026-08-09

### 修正
- **SFTP 在正式環境根本連不上（0.5.155/0.5.156 都中）。** 選好帳密按下連線後，畫面跳一下就回到表單，什麼訊息都沒有。

  原因不在 SFTP 本身：nginx 只對 `(ssh|rdp|vnc|novnc|bmc)/ws` 這幾條路徑轉發 WebSocket 升級標頭，**`sftp` 不在清單裡**。少了升級標頭，nginx 就把它當成普通 GET 轉給後端，而後端在那個路徑上只有 WebSocket 路由、沒有 HTTP 路由 → 回一個 404。瀏覽器只看得到連線被關閉，完全指不到反向代理。本機開發時看不出來：vite 的 proxy 對所有 `/api` 都轉發 WebSocket，只有正式環境才會炸。

  已修：兩份 nginx 範本與安裝腳本都補上 `sftp`；`jt-ipam.sh upgrade` 會**自動把既有站台的 location 補寬**（備份 → `nginx -t` 過了才 reload → 失敗自動還原）。原本四條逐一比對舊清單的替換規則，改成整行改寫，往後新增協定不會再漏掉一半。

- **連不上時不再默不作聲。** WebSocket 在連線建立前被關閉時，畫面會說出來（含關閉代碼），並指出最常見的原因是反向代理沒轉發升級標頭，而不是像原本那樣退回表單、什麼都不講。

- **按下連線後畫面不再跳位。** 連線卡片原本只在「表單」階段置中，一按連線就彈到左上角，失敗又跳回來。現在連線中與失敗都留在原位。

### 測試
- 新增一條對照測試：後端所有 `/<協定>/ws` 端點，都必須出現在兩份 nginx 範本與安裝腳本的清單裡。把 `sftp` 拿掉會立刻紅：這正是這次漏掉的東西。

## [0.5.156] - 2026-08-09

### 變更
- **SFTP 的連線畫面改成與 SSH 主控台同一套。** 上一版的 SFTP 自己長了一套表單（標籤在上、欄位一路往下排），跟 SSH/RDP/VNC 完全不一樣：同一件事在不同協定間長得不一樣，等於要使用者重新學一次。現在是同樣的卡片式表單（左側標籤、認證方式單選、說明區塊、右下角連線鈕），連上後也是同樣的狀態列（綠點膠囊 + 主機名稱 + 協定標籤 + 中斷連線）。

  一併補齊本來就該有的：「**記住此帳密**」（存進與 SSH 同一個個人加密金庫）、**刪除已存帳密**、**中斷後可直接重連**（不必重打帳密）。

- **SFTP 改為獨立開關**（migration 0113）。原本沿用 `ssh_enabled`，開了 SSH 就等於開了傳檔。實務上這兩件事不一定綁在一起：有些主機只想開放送設定檔/取 log，不想讓人開終端機。**授權模型刻意維持與 SSH 相同**：能讀寫遠端檔案的人，實質能力與能開 shell 的人同一級，不該因為「只是傳檔」而放寬。

  **升級時既有資料沿用 `ssh_enabled` 的值**：0.5.155 的行為就是「開了 SSH 就能用 SFTP」，若一律預設關閉，升上來會變成功能無聲消失。要收回的人自行關掉即可。

- **開啟按鈕文字改為「SFTP 檔案」**（原本只寫「檔案」，看不出是哪一種連線）。

### 安全性
- 更新三個間接相依的版本下限（皆為建置期相依，不進瀏覽器）：`nanoid` ≥ 3.3.17（自訂產生器在 size 為 0 時會無限迴圈）、`brace-expansion` ≥ 1.1.18 / 2.1.4 / 5.0.9（未受限的中間陣列造成 DoS）。`pnpm audit` 由 4 個 high 歸零。

## [0.5.155] - 2026-08-09

### 新增
- **SFTP 檔案瀏覽器。** 已經能對一筆 IP 開 SSH 終端機，但要送一份設定檔進去、或把一段 log 抓出來，仍得另外開別的工具、另外記一次帳密。現在 IP 詳細資料多了「SFTP」入口：列目錄、進出資料夾、下載、上傳、新增資料夾、重新命名、刪除，都在瀏覽器裡完成。

  **與 SSH 是同一道門**：同樣的 `can_use_ssh` 權限、同樣的單次 ticket（60 秒、只能用一次、綁定該筆位址）、同樣可以沿用已存的憑證。開啟、關閉、下載、上傳、新增資料夾、改名、刪除都寫稽核記錄（列目錄不寫，那會把稽核洗掉）。

  單檔上限 100 MB、單一目錄最多列 2000 項，兩者都會在畫面上明講而不是安靜截掉。上傳依申報大小截斷，避免宣稱一個大小卻塞進更多。檔案大小抓不到時顯示破折號而不是 0 B，因為那是兩件事。

### 修正
- **主控台在較舊的 Redis 上連不上。** 單次 ticket 原本直接呼叫 Redis 的 `GETDEL`，那是 **6.2** 才有的指令；版本較舊的部署會回 `unknown command GETDEL`，於是 SSH/RDP/VNC/noVNC/BMC **五個主控台全部連不上**，畫面上卻只看得到連線失敗，完全指不到原因。改用 Lua 腳本做同一件事（`EVAL` 從 Redis 2.6 就有），單次性不變。

  這是在用真實瀏覽器驗證 SFTP 時撞到的：單元測試裡的假 Redis 有 `getdel`，所以測再多次也不會發現。

## [0.5.154] - 2026-08-07

### 變更
- **AI 巡檢知道一個網段到底有沒有在掃了。** 一條發現寫著「大量未經監控的 IP 位址…這可能代表存在監控盲點」，並建議檢查監控是否涵蓋該子網路。實際上那個網段**有開啟掃描、有指派代理，233 個位址裡 130 個掃到過**。建議把人指到了錯的地方：那 103 筆真正需要的是清掉過期紀錄，或確認那些主機是否根本不回應探測。

  模型並沒有錯，是我們給的資料不夠：快照裡每個子網路只有 CIDR 與說明，沒有任何欄位分得出「沒在監控」與「在掃，但這些位址從來沒回應」。現在子網路會帶上 `scan_enabled` 與「掃到過幾筆/共幾筆」，並明講：已經在掃、而且掃到很多的網段就是有涵蓋的；在那種情況下叫人去檢查監控涵蓋，等於把他送到錯的地方。

- **每條發現會記錄是哪個模型寫的**（migration 0112）。巡檢是推測，而不同模型的品質差很多；換過模型之後若分不出哪幾條出自哪一個，就無從判斷新的到底有沒有比較好。

- **「AI 推測，非查核事實」改成「依據 IPAM 資料的 AI 判讀，建議自行確認」。** 原本那句是在否定它的價值；它其實是依據事實所做的推測，值得看，只是要自己確認。

- **嚴重度改用該欄格子的底色表示**，不再於每一列左緣畫一條色條。色條把同一件事講了兩次，還讓各列的左緣看起來對不齊，而版面原本得再花一道內縮去補償。

## [0.5.153] - 2026-08-07

### 變更
- **虛擬化頁面的 IP 可以直接點進 IPAM 的那筆位址。** 資料本來就在系統裡，但看到一台 VM 的位址、想確認它在 IPAM 裡登記成什麼，得自己複製那串數字、切頁、貼上搜尋。

  **只有剛好對到一筆時才給連結。** 重疊網段下（不同單位共用 `198.51.100.0/24`，那正是本專案存在的理由）同一個位址字串本來就會有多筆紀錄，而無從得知 VM 的位址指的是哪一筆。這種時候維持純文字：給錯的連結比沒有連結更糟，因為使用者會信它。已用 prod 實際資料核對：79 個 VM 網卡位址中，78 個唯一對應而成為連結。

## [0.5.152] - 2026-08-07

### 新增

- **調查可以匯出報告**（`.md` / `.txt` / `.html` / `.csv`）：事實與 AI 判讀一起帶走，交接、報修單、稽核附件都用得上。完全在瀏覽器端產生，因此**沒有新的相依套件，安裝與升級不必改**。純文字與 CSV 前置 UTF-8 BOM，否則 Excel 開中文是亂碼；Markdown 刻意不加，因為 BOM 會弄壞第一個標題。
- **AI 對話答得出「這個位址有沒有對外開放、開了哪些埠」。** 調查畫面本來就把 NAT 轉發與防火牆規則湊在一起，但要知道去點才看得到；而使用者真正會問的是一句話。這支工具只回事實，不判斷那樣的開放是否恰當：那取決於這台本來該做什麼，只有人知道。權限與 NAT、防火牆清單同一層。
- **AI 判讀改成串流**，顯示已經過幾秒、產出幾個字，不再是一顆按下去一分鐘毫無動靜的按鈕。思考與產出分開計數，因為會思考的模型前一段時間只吐思考內容。
- **AI 判讀現在知道哪些樣態對這台機器是正常的。** 一台有二十個域名指向它的反向代理，被判讀成「DNS 記錄與主機名稱來源之間存在顯著的矛盾」：模型只是照做，因為提示詞要求它指出矛盾，而沒有任何地方說那種樣態對代理主機是常態。現在會先從事實算出角色訊號一併送出，並明講：誤報矛盾比不報更糟，因為它會把真正的矛盾淹沒。
- **VMware 的網卡會記錄 port group。** 那一欄一直空白是因為根本沒讀過它，而空白分不出「沒有這個資料」與「抓失敗」。
- **裝置可以依子網路篩選**，清單與細節頁也看得出一台是虛擬還是實體。虛實由虛擬機清單推導而不是另存欄位：不製造第二份需要維護、而且遲早會過期的真相。
- **IP 可以依網卡 MAC 自動掛回所屬裝置。** 多網卡機器的第二個位址通常沒有裝置關聯：既有的 LibreNMS 同步只掛主要 IP。於是裝置頁的 IP 清單不完整，AI 巡檢還把這樣的一組報成「重複的 IP 紀錄」，而那個 MAC 從頭到尾就寫在該裝置的 `eth1` 連接埠上。系統早就知道，只是沒去用。

  **預設關閉，要開得自己動手。** 升級之後安靜地多出一個每五分鐘改資料的作業，沒有人要求過這種事。可以限定只在指定的子網路內作用（比照本專案每個整合都有的 `scope_subnet_ids`），開啟前也可以**預覽**會掛上哪些：那正是讓第一次執行值得信任的依據（41 筆候選中有 39 筆的主機名稱獨立佐證了同一個答案）。

  十條規則決定**什麼時候不動手**，沒有一條是想猜得更聰明：既有關聯永不覆寫、也不移除；同一個 MAC 對到多台裝置就不猜；裝置欄被人手動改過（含清空）的 IP 從此不再插手（少了這條，使用者清掉一個掛錯的關聯，下一輪就會被掛回去）；協定保留的 MAC（VRRP、HSRP）依定義會出現在多台機器上；格式不合與非單播的 MAC 一律拒絕，因為連接埠的 MAC 欄位是自由文字且可手動編輯，而 `"N/A"` 正規化後會變成非空的 `"a"`，足以拿去當查表的鍵；主機名稱指向另一台裝置，代表兩條獨立線索互相矛盾；跨單位衝突要尊重，IP 本身沒有單位時往子網路取；封存的子網路不碰。

  每一筆掛上都寫進 IP 異動記錄並註明依據，可回溯、可還原。每一輪則同時記錄掛上與各類跳過的筆數：「全部被守門擋下」不能看起來跟「沒事可做」一樣。

  有一個殘留風險是寫出來而不是含糊帶過的：關聯掛上後不再重新評估，網卡日後換到別台機器，那條關聯會靜靜變錯。那屬於事後偵測要解的問題，不該在寫入端疊更多猜測。

- **登入失敗會說清楚是哪一種失敗。** 後端掛掉時所有請求都是 502，登入頁卻仍顯示「請確認帳號密碼」：把服務故障說成使用者打錯密碼，於是人會一直重打、開始懷疑自己的帳號被停用，而真正的問題在別處。只有 401 才代表伺服器真的驗過並拒絕了憑證；連不上、5xx、限流、帳號鎖定現在各自說各自的話，屬於伺服器端的那幾種還會直接指向 `systemctl status jt-ipam-backend`。

## [0.5.151] - 2026-08-07

### 變更
- **升級沒辦法自己修好語意搜尋，所以設定頁改成把話講出來，而不是繼續沉默。** 0.5.148 修好了出廠預設、也讓失敗會回報，但對既有站台這些都不會自動生效：資料庫裡存過的嵌入模型優先於新預設、替代模型仍要自己在 LLM Server 上 pull、既有資料的向量要跑過重建索引才會有。升上來的站台語意搜尋依舊沒有結果，畫面上依舊沒有任何說明：跟修之前一樣沉默。

  設定頁現在**載入時就自動驗一次維度**，模型的輸出與資料庫欄位對不上會直接寫出來。另外加上「**重建索引**」按鈕：那個端點一直都在，只是介面上沒有任何入口，於是使用者根本沒有辦法讓語意搜尋真的開始運作。中英安裝指南也各補了一段「從舊版升級的人請特別看」，明列那三件只能手動的事。

  做到全自動既不可能也不該：本專案沒辦法去別人的 LLM Server 上 pull 模型，而使用者自己選過的模型，升版不該悄悄改掉。能做的是讓失敗大聲說話，並且把修復收斂成一次點擊。

## [0.5.150] - 2026-08-06

### 修正
- **VMware 主機完全無法新增。** `POST /api/v1/esxi` 每次都回 422 `extra_forbidden`，整合從發布的那一刻起就不能用，而且是連續兩版帶著這個問題出去。

  備援位址欄位加在了 model、migration 與前端表單，卻**一個 schema 都沒加**。本專案的請求 schema 一律禁止未知欄位，而表單每次都會送這個鍵（留空時送 `null`），於是每一次送出都被擋下。既有的 33 條 ESXi 測試全綠，因為它們測的是 SOAP 解析與同步：**沒有一條經過 schema**。

  現在新增與編輯都收得下，清空時存 NULL 而非空字串，並補了 8 條端點測試，其中一條**一字不差照抄表單送出的 payload**（含客戶那種全部留空的情況）。另有一條守門測試斷言 **model 上每個非內部欄位都必須能透過 Create/Update schema 抵達**，刻意不對外開放的欄位要明確列出：讓這一類缺陷下次會大聲失敗。全庫 50 個請求 schema 掃過，沒有第二個同類問題。

  前端的 client 型別是 `Record<string, unknown>`，所以型別檢查從頭到尾沒有察覺。已經收緊，但這只擋得掉打錯字，擋不掉前後端不同步；真正抓得到的是那些實際打到後端的請求測試。

## [0.5.149] - 2026-08-06

### 變更
- **VMware ESXi / vCenter 整合終於寫進 README 與專案網頁**。它是 0.5.148 的主打功能，卻在這兩處一個字都沒有：README 裡 Proxmox VE 出現 5 次，VMware 0 次。沒有人知道存在的功能，等於不存在。
- **「掃描節奏」改成「掃描頻率」**。節奏不是台灣的說法。
- **各探測的間隔改成「名稱｜數值｜換算」三欄對齊**，不再是六個各佔一整列的欄位。六種探測會把對話框拉成長長一條，要比較兩個間隔還得上下捲。

### 修正
- **路徑追蹤改成一跳一列即時出現**，不再是按下去一分鐘毫無反應。沒有回應的躍點必須等滿逾時才能確定，15 跳要 30～60 秒：那段期間畫面完全沒有動靜，使用者分不出是在跑、卡住、還是壞了。

  這裡有一個不實測就會安靜失效的地方：`tracepath` 的 stdout 接到 pipe 時是**整塊緩衝**的，所有行會等行程結束才一次湧出（實測 6.02 秒時全部到達）。指令改由 `stdbuf -oL` 帶起來之後，才真的是 +0.02、+3.02、+6.03 逐行送達。回應另外帶 `X-Accel-Buffering: no`，因為 nginx 預設會把整個串流憋到結束。少了其中任何一個，串流的程式碼看起來都對，畫面上卻什麼都不會改變。

- **Ping 的封包之間有間隔了，而且兩條路徑一致。** 選「次數 10」按下去立刻就出數字：它確實送了 10 個也收了 10 個，但整批在 53 毫秒內打完。50 毫秒的連發看不到抖動、看不到間歇掉包，對 ICMP 有速率限制的裝置還會回報出不存在的遺失。更嚴重的是兩條路徑量的不是同一件事：能開 ICMP socket 的機器 0.05 秒跑完，退回外部 `ping -c 10` 的約 9 秒，而你拿到哪一種取決於這台機器。現在兩條都是 0.25 秒間隔（10 次約 2.3 秒），已在 prod 實測核對。
- **IP 懸停摘要把兩個英文原始值並排顯示**（`active` 與 `unknown`），看起來像一個自相矛盾的狀態。那其實是兩個不同的欄位：一個是登記的用途，一個是監測實際量到的存活。現在分成兩列各自標示，並沿用全站既有翻譯，`online (scanner)` 會顯示成「上線（scanner）」。另外補了元件測試直接斷言畫面上畫出什麼：這種純顯示的缺陷，型別檢查抓不到。

## [0.5.148] - 2026-08-06

### 新增

- **可接 OpenAI 相容端點的 LLM。** 供應商設定在 Ollama 之外多了 OpenAI 相容模式，可接 ChatGPT、vLLM、LM Studio、OpenRouter 等，以及 Ollama 自己的 `/v1` 相容層。

  **預設仍是 Ollama，要切換得自己動手。** 這個專案的前提是「自架模型、資料留在自己的網路裡」；把網段、主機名稱與拓樸送到外部服務，是使用者要明確做的決定，不是升版就自動改變的行為。設定頁在選了外部供應商時會直接把這件事寫出來，不留給人自行意會。

  兩家的差異是實際存在的，逐項處理而非含糊帶過：對話與嵌入的路徑不同、回應結構不同、`options`（`num_ctx`）是 Ollama 專屬送過去會被拒絕，模型清單走 `/v1/models` 而不是 `/api/tags`。最後這項若漏掉，模型下拉會安靜地變成空的，畫面上沒有任何線索說明原因。使用者填的網址已經以 `/v1` 結尾時不會重複補一次。沒設定金鑰就不送，因為本地端點多半不需要，而空的 `Bearer` 會被判成認證失敗。

  金鑰**加密存放**（AES-GCM，使用專屬 AAD），與本專案其他機密一致：雲端服務的付費憑證不該以明文躺在 `system_settings` 裡，讓資料庫備份或一次誤開的 `psql` 就看得到。金鑰不會回傳到瀏覽器，設定頁只顯示「已設定」。

- **VMware ESXi / vCenter 整合（Beta）**。同一套實作**同時涵蓋單機 ESXi 與 vCenter**：兩者都是 `/sdk` 上的同一組 VIM API，ContainerView 把清單層次的差異吸收掉了。虛擬機寫進**與 Proxmox 相同的資料表**，所以拓樸、AI 對話與 MCP 的 `list_vms` 一行都不必改。

  **SOAP 是自己送的，沒有用 pyvmomi**。那個 SDK 會繞過 `safe_request`（也就是做 SSRF 檢查、每次重導向後重新驗證 URL、套用設定的 TLS 驗證的那一層），而本專案每一個對外整合都走它。唯讀的清單查詢其實只需要五個呼叫，為了省一點功夫而在安全架構上破例並不划算。順帶的好處是不必新增任何套件。

  全程唯讀，不對 ESXi 寫入任何東西。解析刻意容忍缺欄位，因為那些在正常運作下就是會缺的：關機的 VM 沒有 `guest.*`、沒裝 VMware Tools 的回報不出位址、範本沒有 `runtime.host`。分頁的續抓 token 一定會跟完，因為漏掉它會**無聲地**少掉大型環境的後半。

  設定頁的「測試連線」逐步回報，而不是只給成功或失敗：卡在哪一個呼叫才是要知道的事。密碼打錯會顯示 VMware 自己的訊息：VMware 把認證失敗包成 SOAP Fault 用 HTTP 500 送回來，不處理的話看起來只是「伺服器錯誤」。

- **虛擬化檢視頁拆成「虛擬化 (Proxmox VE)」與「虛擬化 (VMware)」**，各自只列自己平台的內容。

- **語意搜尋從來沒有真的運作過，而且是每一套安裝都一樣。** 出廠預設的嵌入模型回 4096 維，資料庫欄位是 `vector(768)`，所以每一筆索引寫入都丟例外，然後被一個 `return False` 吞掉。prod 上三張表的 embedding 全是 0 筆。畫面上從來沒有任何訊息說過這件事：整表重建索引回報的是 `{subnets: 0, ip_addresses: 0, devices: 0}`，跟「本來就沒有東西要索引」長得一模一樣。

  改了三處，因為真正的缺陷是那份沉默：重建索引現在會回報**失敗幾筆、原因是什麼**（同一支在 prod 上再跑一次就說出 `failed: 97` 與維度不合的細節）；設定頁多了**檢查維度**按鈕，實際跟模型要一次向量，把「模型回幾維、欄位要幾維」講出來；預設模型改成 768 維的 `granite-embedding:278m`。

  換哪一個是**測出來的，不是看維度數字挑的**。`nomic-embed-text` 同樣是 768 維，但對不同的中文描述回**完全相同的向量**：它是英文專用模型，那些中文被吃成同一串未知詞。用它會看起來像修好了，實際上排序是亂的。真正採用的模型是拿現場實際在用的描述驗過、連只差一個字的兩段都分得開，才敢換上去。

### 變更
- **掃描代理的每一種探測都可以設定間隔了**，不再只有重量探測。後端本來就接受全部七種、也各自對最小值做把關；輕量那六種只是沒有欄位可設，所以一直卡在預設值。頁面同時算出實際頻率（「目前每 5 分鐘掃一輪」），因為快迴圈等於最短的輕量間隔：這個耦合關係原本只存在於程式碼裡。
- **i18n 檢查改成單雙引號都掃**。原本只比對 `t("…")`，於是 `t('addresses.os')` 整條被跳過：那個鍵並不存在，畫面上直接顯示原始鍵名。強化之後它立刻被抓出來，而且全專案就這一個。
- **調查視窗的交換器位置改用 `裝置@埠號`**，與 IP 詳細資料頁一致。格式化函式抽成共用，不再各寫一份：兩份實作遲早會有一份忘記跟上。

### 修正
- **整表重建索引會與整合同步互鎖**、整批中止：它把 `ip_addresses` 的每一列放在同一個交易裡，而 `jt-ipam-sync` 每五分鐘就在更新同一批資料。改成分批 commit，衝突視窗從整張表縮到 25 筆。這是在 prod 上第一次真的跑得動重建索引時撞出來的。

## [0.5.147] - 2026-08-05

### 修正
- **在 `net.ipv4.ping_group_range` 改不動的主機上，Ping 工具現在能用了**，也就是所有 LXC 容器，因為核心是宿主的。安裝與升級本來就會偵測這種情況、而且會**讀回設定值確認真的生效**（不是寫了檔案就當成功），但接著只是印出說明、把事情丟回給管理者。現在兩條路徑會自己套用替代方案：以 systemd drop-in 授予後端 `CAP_NET_RAW`，並把 `CapabilityBoundingSet` 收斂到只剩這一個能力，比服務原本的預設更嚴格。

  已在非特權 LXC 容器實測：容器內的 capability 邊界是全開的，**不需要動 Proxmox 宿主**。`AmbientCapabilities` 由 systemd 直接授予，因此不受 `NoNewPrivileges=yes` 影響：那個設定正是讓 `setcap` 那條路無聲失效的原因。

  兩條路徑接著都會**讀回執行中的服務實際拿到什麼**，並明講 ping 到底能不能用。寫了 unit 檔不等於生效：那正是 sysctl 那條路踩過的坑（檔案寫好了、值從未套用，ping 一直是壞的卻看起來設定完成）。不想授予可設 `JT_IPAM_NO_NET_RAW=1`；其餘連線檢查（TCP/UDP/TLS/HTTP）本來就不需要任何權限。

### 變更
- **API 手冊改成一次只顯示一節**，不再是一整頁 16 節、目錄只能在裡面跳來跳去。左側目錄會標示所在位置，每一節底部有上一節/下一節：手冊是要讀完的，不只是跳著查。分節是在執行時做的，所以關掉 JavaScript 整份仍然完整可讀，`#錨點` 深連結、瀏覽器上一頁/下一頁與語言切換也都照常。

## [0.5.146] - 2026-08-05

### 新增
- **調查模式**。在位址上按一個鈕，把散落在各處的線索收進同一個畫面：本身的紀錄、重疊網段下同一位址的其他紀錄、各來源分別回報的主機名稱與 OS、監控涵蓋、ARP 歷史、近期異動，以及（具全域讀取權限者才有的）DNS、NAT、防火牆規則。**矛盾之處會算出來放在最上面**，那正是這個功能的重點：各來源的主機名稱對不上、已失聯的 agent 還掛在這個位址、同一個位址上看過好幾個不同的 MAC。

  這週修掉的兩個問題，追查時每次都得在六個畫面之間翻。那個把 macOS 算到 Linux VM 頭上的位址，檔案一拉出來整個故事就在上面：四個來源四個不同的名字，加上一個已失聯的 macOS agent 還掛著。

  事實與推測分開：檔案是查得到的事實，模型的判讀要按了才產生，而且標明是推測。模型不可用時這個功能仍然完整可用：真正省時間的是把線索收在一起，不是那段敘述。AI 對話與 MCP 也能用（`investigate_ip`）。

## [0.5.145] - 2026-08-05

### 新增
- **異常偵測新增三條規則**，全部是算得出來的事實，不是推測：
  - **懸空 DNS**：A/AAAA 記錄指向 IPAM 裡根本不存在的位址。對外網域時這是**子網域接管**的前置條件：名字還解析得到、位址已經沒人管，誰拿到那個位址就等於拿到那個名字。只看 A/AAAA，因為 CNAME 的值是名字不是位址，拿去比對 IP 必定「找不到」。線上實測 8 筆，其中一筆指向 Docker 的橋接位址。
  - **重疊網段的重複紀錄**：同一個位址在互相**包含**的兩個子網路裡各有一筆。兩個單位登記一模一樣的 CIDR 是刻意支援的多租戶用法，**不報**；包含關係則幾乎必定是誤建。要報的理由是：整合同步只會標到其中一筆，另一筆的存活狀態就此凍結，線上就這樣讓一台正常運作的機器顯示離線、可用率 0%。
  - **可疑的變更**：單一帳號短時間大量刪除、同一來源反覆登入失敗、以及任何權限/帳號/token 的變更。**沒有操作者的刪除會排除**：那是整合同步刪掉自己的舊資料再重建（實機上一次同步 19 分鐘刪了 967 筆），算進來的話清單第一名永遠是例行作業，真正的人為誤刪反而被埋掉。「非上班時段」刻意不做：它需要可靠的時區與工時設定，而一條會誤報的規則會訓練人忽略整個清單。

### 變更
- **AI 巡檢「依據資料」的主機名稱懸停也會顯示摘要卡**，與 IP 一致。兩者都是查證這筆發現的線索，查起來的成本就該一樣。

## [0.5.144] - 2026-08-05

### 新增
- **裝置頁顯示資安組態評估（SCA）**。Wazuh 會依基準（CIS、廠商自訂）逐項檢查每台主機並給分，jt-ipam 現在把結果存進 agent 並顯示在 Wazuh 卡片上。一台機器跑多個基準時顯示**分數最低**的那一個：挑好看的等於自我安慰。線上實測 35 台有資料，最低的一台 23 分（112 項通過、361 項未通過）。

  這裡刻意**不是**漏洞（CVE）數。Wazuh 在 4.8 已把漏洞端點全數從 manager API 移除（我把這台伺服器實際提供的 150 條路徑逐條列出確認過，沒有任何一條與漏洞相關），唯一剩下的來源是 Wazuh Indexer。接上去要多一組長期儲存、且**讀得到整個 SIEM 所有告警**的憑證，換來的只是兩個數字，還要綁在一個未來改版可能更名的內部索引名稱上。這筆交易不划算，所以不提供這個整合；先前寫好的 Indexer 版本在發布前就撤掉了，而不是半推半就地送出去。

### 變更
- **整合遇到不明確的位址時不再用猜的**。重疊網段下（兩個單位都用 198.51.100.0/24），同一個 IP 字串是兩台不同機器。Wazuh 原本用 dict 建對應表（後面的列無聲覆寫前面的）、LibreNMS 取第一筆，所以資料落到哪一筆紀錄取決於資料庫的回傳順序。兩者現在都改成：一個位址對應到多筆就**不對應**，並回報跳過了幾筆。因為**掛錯比沒有更糟**：沒有資料您會去查，掛錯了您不會發現；跨單位時那更是資料外洩。在該整合設定「限定子網路範圍」把候選縮回一筆，就會恢復對應。

## [0.5.143] - 2026-08-05

### 修正
- **Wazuh 卡片對從未檢查過的機器顯示「0 / 0」個漏洞**。抓取漏洞的程式打的是 manager API 的 `/vulnerability/*`，那些端點在 **Wazuh 4.8 就已移除**（線上這台是 4.14.5，直接回 404）。例外被吞掉、欄位維持 NULL、畫面把 NULL 顯示成 0。對一台從沒檢查過的機器宣告「沒有漏洞」，比什麼都不顯示更糟。

## [0.5.142] - 2026-08-05

### 修正
- **AI 巡檢的發現逐次累加，而不是取代**。四次排程執行下來累積了 62 筆未處理，大半是同樣那幾件事換句話說。指紋是「分類＋引用到的 IP 集合」，而模型每次分組的方式都不同：`{.97,.46,.129} ＋ {.54}` 隔天變成 `{.54,.129,.46} ＋ {.97}`，指紋就不一樣了。巡檢是「現在有什麼問題」的快照，不是逐次累加的流水帳，所以每次執行改成**對齊**未處理清單：仍然存在的保留原本的發現時間、已經不在的移除、已忽略的維持原樣當作抑制的依據（不再每輪補存一份複本）。
- **搜尋結果會標出是哪一個子網路的紀錄**。重疊網段下同一個位址本來就會有多筆，但兩列長得一模一樣，而其中一筆顯示上線、100% 可用，另一筆顯示離線、0%，因為一個子網路有開掃描、另一個沒有。
- **主機名稱來源的標籤不再提供刪除**。那些是「各來源分別回報了什麼」的觀測記錄，實際採用哪一個由主機名稱優先序決定。給一個 X 會讓人以為要在那裡挑，而且刪掉之後下次同步又會回來。

### 新增
- **DHCP 固定分配已納入同步並顯示**：這個位址是不是被綁給特定網卡，而不是動態發放。**我們支援的每一種 DHCP 來源都做了**：OPNsense（Kea 的 reservation **與** config.xml 裡 ISC 的 static mapping，實機上兩台防火牆剛好各用一種，所以兩條路都得走）、pfSense 的 static mappings、Windows DHCP 的保留位址、FortiGate 的 `reserved-address`。IP 詳細資料頁以「固定分配」標籤顯示，附上綁定的網卡與來源 DHCP 伺服器；IP 清單則以 icon 呈現。沒有 IP 的項目會略過：那種靜態對映只是「認得這張網卡」，並沒有保留任何位址。

  這件事之所以重要，是因為 0.5.141 修掉的那個張冠李戴（一台筆電的 OS 被算到 VM 頭上）：出問題的那個位址是**動態**的，才會被回收給別台機器。有固定分配的位址不會被回收，所以「這個位址是不是綁死的」正是資料看起來掛錯機器時最該先確認的一件事。

## [0.5.141] - 2026-08-04

### 新增
- **對外曝險偵測**，在異常偵測底下新增一類：哪些內部主機從外面連得到，而它的狀態是否說得過去。四條規則：對外開放但完全沒有監控涵蓋、已離線卻還對外開放、所在子網路已歸檔卻還開著、DNS 還指著一台已離線的主機。**只讀已經同步進 jt-ipam 的資料**（NAT 規則、防火牆規則、DNS 記錄），偵測過程不會連線到防火牆或任何設備。放在異常偵測而不是 AI 巡檢是刻意的：這些是算得出來的事實，可以直接講，不必加「可能」。AI 對話與 MCP 也能透過 `list_anomalies` 問到。

### 修正
- **一台 macOS 的身分被貼到了 Linux VM 上**。某個 IP 顯示 OS 是 macOS（來源 Wazuh），但它的 MAC 是 Proxmox 的、PVE 裡也沒有任何 macOS 的 VM。追下去：Wazuh 的 agent `laptop-a1.local`（一台筆電，狀態 disconnected）身上還記著幾個月前拿到的那個 DHCP 位址，而那個位址早就被回收給一台 VM 用了。我們只用 IP 比對 agent，過期的登記就這樣勝出。現在的判準是：**agent 已失聯、而這個位址在它失聯之後還被偵測到活著 → 不採用它的資料**；只是關機的機器（沒有更新的存活證據）仍然保留原本的資訊。對外曝險的「有監控涵蓋」也照同一個判準：失聯的 agent 沒有在看任何東西。
- **AI 對話把識別字中間的底線渲染成斜體**。`recent_ip_changes` 顯示成 recent*ip*changes。CommonMark 明訂字中間的底線不算強調，就是為了 snake_case 這種名稱；我們自己那支極簡渲染器少了這個條件，連行內程式碼裡的識別字也一起被拆掉。

### 修正
- **OPNsense 的 NAT 規則全部被記成停用**。config.xml 的解析原本只判斷 `<disabled>` 這個元素**存不存在**，但這台防火牆是明寫值的：`<disabled>0</disabled>` 代表啟用，只看存在與否就會讀成停用。實機上 44 筆 NAT 全被標成停用，修好後是 28 筆啟用、16 筆確實停用。解析改成兩種寫法都吃（舊版只有元素、新版明寫 0/1），JSON API 那條路徑的同類問題（`bool("0")` 會是 `True`）也一併修掉。這也正是對外曝險偵測一開始查不到東西的原因：錯的是它讀到的資料，不是規則本身。
- **三個元件在畫面上用了卻沒有 import**，執行時會安靜地消失，它的插槽內容原地變成一段放錯位置的純文字：編輯機房/地點時的單位下拉、子網路詳細資料頁的 IP 篩選框、VLAN 頁的成員子網路標籤。CI 新增一項檢查，掃描每個 `.vue` 是否用了沒 import 的 `<n-…>` 元件：這類問題型別檢查、lint、build 全都會過。

## [0.5.140] - 2026-08-04

### 新增
- **AI 巡檢的發現可以一次全部清除**，讓下一次巡檢從空白開始。這是**刪除**，刻意不是「全部忽略」：忽略會留下指紋，往後每一次巡檢遇到同一件事都會自動略過。用忽略實作清除，等於把你正想重新檢視的東西永久埋掉。已忽略的也一併刪除，因為那些記錄正是「不要再報這件事」的依據，留著就等於沒清。確認視窗會把後果講明白，操作也會寫入稽核記錄。
- **功能地圖頁補上 AI 巡檢**（docs/features.html）。首頁本來就有介紹，功能地圖漏了。

### 變更
- **AI 巡檢的統計數字改用全站統一的大小**（24px）。原本巡檢頁是 20px、儀表板區塊是 22px，跟正上方的 KPI 卡片並排時看起來小一號。

## [0.5.139] - 2026-08-04

### 新增
- **AI 巡檢的發現可以依分類篩選**（對外暴露/疑似遺留/資料衝突/命名不符/監測涵蓋/政策落差/其他），就放在原本的嚴重度篩選旁邊。每則發現本來就掛著這個標籤，看得到卻不能篩，等於要從一整頁高嚴重度的發現裡用眼睛挑出「所有暴露的管理介面」。

## [0.5.138] - 2026-08-04

### 修正
- **裝置清單永遠只顯示前 200 台，而且搜尋框搜不到其餘的**。某站台有 272 台裝置，儀表板顯示 272、裝置頁卻是「共 200 筆」。清單只抓了一頁，頁面上的搜尋又只在「已經載入的那幾筆」裡過濾：於是新增的裝置只要名稱排序落在前 200 名之外，就會**清單看不到、用名字也搜不到**，但從機櫃點進去卻正常（那是依機櫃查詢，結果集很小）。客戶回報的原話是「新增設備都無法顯示出來，打名字搜尋也是一樣」。現在清單會分頁抓完整份，搜尋改由伺服器端執行（名稱/型號/序號/說明，不分大小寫），搜得到尚未載入的裝置。超過 5,000 台時會明講「顯示 N/共 M 筆」，不會安靜地截斷。

### 新增
- **AI 對話與 MCP 可以問異常偵測了**（`list_anomalies`）：IP 衝突、MAC 變動、失聯 IP、未授權 IP、非法 DHCP 伺服器。AI 巡檢的發現原本就問得到（`list_ai_findings`）。兩者刻意用不同方式回覆：異常偵測是量到的事實，可以直接講；AI 巡檢是模型的推測，回覆時會標明並附上依據資料。這支查詢是唯讀的，且明確不會像排程掃描那樣發出通知。

### 資安
- **AI 巡檢的發現，非管理員可以透過 AI 對話問到**。0.5.137 已把巡檢的 REST 端點整支收成限管理員，但 MCP 工具還留在低一級的「全域讀取」：有萬用讀取權限的唯讀檢視者，選單裡進不去巡檢頁，卻能在對話裡把結論問出來，等於同一份資料兩道門、兩把不一樣的鎖。巡檢與新增的異常偵測工具現在都限管理員；原本就會擋「未歸類工具」的那條測試也認得新的管理員層級，之後新增工具一樣不選層級就過不了。

### 變更
- **可用率追蹤清單的排序按鈕補上 icon**，與全站其他按鈕一致：那個對話框裡就只剩這幾顆是純文字。
- **裝置詳細資料頁可以刪除裝置**。原本刪除只在清單上，而找不到的裝置，恰好也是在清單上刪不掉的那些。

## [0.5.137] - 2026-08-03

### 變更
- **AI 巡檢整支限管理員**。功能移進管理區之後，權限就要跟位置對得起來；原本「看發現」只需要全域讀取權限，會出現「選單看不到、直接打網址卻進得去」，那是最糟的一種：看起來有管控，實際上沒有。前端路由與儀表板區塊也一併收斂（非管理員看到區塊只會拿到 403，等於放一塊壞掉的畫面）。理由不只是位置：巡檢結論本身就是一份跨部門的弱點清單（哪些網段沒監測、哪些管理介面放在一般網段），不該給只被指派特定物件的帳號看。
- **AI 巡檢清單加上可排序的欄位標題**（嚴重度/狀況/日期時間/動作）。發現本身是長文，做成表格反而難讀，所以只把「可以排序的那幾件事」做成標題列。預設嚴重度由高到低；同嚴重度時以時間為第二順位，順序才不會每次重整就跳動。

## [0.5.136] - 2026-08-03

### 修正
- **`ping` 工具在「非特權 ICMP socket 開得起來」的機器上直接 500**。uvloop 沒有實作 `loop.sock_sendto` / `sock_recv`，那條路一呼叫就丟 `NotImplementedError`。諷刺的是**開不起來**的機器反而正常（會退回外部 `ping`），也就是說，照著我們自己給的排除說明去放寬 `net.ipv4.ping_group_range` 之後，才會踩到這個錯。已加退路，實測本機 ping 127.0.0.1 與閘道都正常回應。

### 變更
- **異常偵測可以指定要看哪些子網路**（異常偵測頁的「偵測範圍」，或子網路編輯頁的「納入異常偵測」，兩處寫的是同一個欄位）。訪客、實驗、外包商網段本來就一直有異常，關掉才不會把真正該處理的埋掉。
- **未授權 IP 不再被 169.254.x.x 灌爆**。那是機器 DHCP 拿不到位址時自己指派的 link-local，是「沒拿到 IP」的徵狀，不是有人偷接東西：一台正式站台的清單 53 筆全是這個，真正該看的完全被埋掉。同時排除多點傳送/保留位址，以及網段的網路位址與廣播位址（那兩個不對應到任何一台機器），還有落在所有子網路之外的位址（本來就不是這套 IPAM 在管的）。
- **AI 巡檢移到「管理」區，排在異常偵測後面**。兩者都是「找問題」，但**刻意不合併**：異常偵測講的是量到的事實（ARP 就是看到兩個 MAC），AI 巡檢是模型的推測、可能講錯。混成一份清單會分不出哪些結論可以直接相信。
- **ping 送不出封包時，旁邊多一個「怎麼修？」**，點開直接給兩種可照做的設定（放寬 `ping_group_range`/給服務 `CAP_NET_RAW`），並說明兩者的權限差別。原本只說了「壞了」，沒說要做什麼。
- **連線診斷獨立成自己的頁籤**。它會真的從伺服器送封包、有次數上限、會寫稽核記錄，跟同頁上方那些純計算工具性質完全不同，混在一起容易讓人以為那也只是算一算。
- **AI 巡檢：高/中的發現左邊加一條色條**，一眼看得出哪幾筆要先處理（低不加，每列都有色條等於沒有重點）。統計數字改為有框線的卡片，跟儀表板其他 KPI 一致。
- **AI 巡檢的說明文字不再提前折行**。原本設了 78ch 的行寬上限，但中文一個字約等於兩個 `ch`，換算下來只有 39 個字，寬螢幕上右邊空一大片、每兩三個字就折一次。
- **可用性追蹤可以設定排序**（編輯追蹤清單裡）：依 IP/主機名稱/可用率，遞增或遞減。沒有資料的一律排最後：那不是「可用率 0」，是「不知道」。

## [0.5.135] - 2026-08-03

### 新增
- **非法 DHCP 伺服器偵測**（掃描代理）。代理在網段上廣播一次標準的 DHCPDISCOVER，把所有回應的主機記下來；**任何在發 IP、卻沒有被標記為 DHCP 伺服器的主機**，都會在「異常偵測」頁最上方以紅色警示列出（含 IP、子網路、MAC、廠商、它發出的位址與指定的閘道）。這是少數「一出現幾乎必定有事」的異常：常見來源是有人接了家用路由器，或某台虛擬機忘了關 DHCP，結果把錯的位址與閘道發給整個網段。
  - **預設關閉**：它會在網段上廣播，該不該做由管理員在各子網路的掃描設定裡逐個決定。
  - 只送 DISCOVER、不送 REQUEST：不會真的拿走一個位址。
  - 「合法與否」是**查詢時**才比對的，不是寫死在觀測記錄裡：事後把某台標記為合法，舊記錄會跟著變成合法，而不是留下一筆永遠錯誤的「非法」。
  - 比對帶著子網路一起看：重疊網段（多個單位共用 198.51.100.0/24）下，別的網段的標記不會被誤用成這個網段的授權。
  - 經由 DHCP relay 轉送的回應不算非法：那台伺服器本來就不在這個網段上。
- **子網路可以逐個決定要不要納入 AI 巡檢**（子網路編輯頁的勾選框，或 管理 → LLM / AI 的多選一次挑）。兩處寫的是**同一個欄位**，改哪邊都一樣。敏感網段可以完全排除，不送給模型。
- **AI 巡檢**：讓語言模型定期檢視這套系統管理的 IPAM 資料，找出可疑、不合理或有資安疑慮的地方（久未出現卻仍登記在用的位址、名稱與實際用途對不上的主機、重複或互相矛盾的登記、完全沒有監測來源的網段…）。三個入口：左側新增「AI 巡檢」頁、儀表板新增摘要區塊、管理 → LLM / AI 可設定是否啟用排程與執行時刻（預設關閉）。排程跟著既有的同步排程跑，不另建工作；頁面上另有「**立即執行**」按鈕，不必等排程。
  - **取樣先過權限**：巡檢只看得到執行身分看得到的資料，不是把整個資料庫倒給模型。
  - **每一筆發現都附依據資料**，IP 可以直接點過去查證。沒有依據，那些話就只是無從查核的斷言。
  - **模型輸出一律當成不可信輸入**：自創的嚴重度與分類會被降級、長度截斷、解析不出來就整批不存。
  - 「這次沒發現問題」與「模型壞掉了」分開處理：混為一談的話，不是把故障當成平安，就是把平安報成故障。
  - 發現內容用**執行者的介面語言**撰寫（繁中/英文）。
  - **巡檢用哪個模型可以另外指定**（管理 → LLM / AI）。留空＝沿用 AI 對話的模型。巡檢是一次送進大量資料的批次工作，跟互動對話的取捨不一樣：可以指定較大的模型換判斷品質，或較小的省算力。
  - **排程設「每天幾點幾分」，可以設多個時刻**（不是「每 N 小時」）。間隔式排程會跟著每次的執行時間往後漂，跑幾天之後就沒人說得準它是在半夜還是上班時間打 LLM。時刻以伺服器時區為準，設定畫面會直接寫出目前是哪個時區。
  - **資料依模型的上下文長度自動切批送**，執行時顯示目前跑到第幾批、共幾筆 IP、用哪個模型、已找到幾筆，並附進度條與已耗時。
  - **改成背景作業**：按下「立即執行」馬上返回，巡檢在背景跑。可以關掉分頁、切到別頁、重新整理，回來還看得到進度與結果。原本綁在連線上，一離開頁面整個作業就被取消，跑了十幾分鐘的東西一點都拿不回來。
  - 已經有一次在跑時再按會被擋下（回 409），不會排隊：兩次同時跑不是變快，是互相拖死同一台 LLM。
  - **限制單批產出長度**：實測看過模型卡在重複輸出的迴圈裡，一批寫到 54,000 字還沒停，把整個逾時燒完才失敗。
  - **忽略是「往後都忽略」，而且可以反悔。** 判定為誤報按下忽略後，之後的巡檢再找到同一件事會自動歸入已忽略，不會每天跳回來（比對的是「分類＋依據資料的 IP 清單」的指紋，不是標題；標題每次都是模型重寫的，用標題比對等於幾乎比不中）。誤按了就切到「已忽略」按「取消忽略」放回未處理。
  - **關掉模型的思考模式**：思考過程也算在產出額度裡，實測 gemma4 一批寫了 10,401 字的思考，真正的答案因此被切斷、三批全部解析失敗，一筆發現都沒存下來。關掉之後同一份資料順利跑出 5 筆發現。舊版 Ollama 不認這個參數時會自動退回重送。
  - **巡檢的上下文長度（num_ctx）可以另外設定**，留空＝沿用對話模型。這個值決定一批塞得下多少筆資料：開大批次變少、整體更快，代價是記憶體/VRAM。
  - **被切斷的 JSON 會撿回已經寫完的那幾筆發現**，而不是整批丟掉。只有連一筆完整的都撿不到才算失敗。
  - 排程的「上次執行時間」獨立記錄，不是拿最後一筆發現回推，否則一次乾淨的巡檢什麼都不會寫，排程就會判成從沒跑過，每一輪同步（約 5 分鐘）再打一次 LLM。
- **AI 對話與 MCP 補上近期新功能**：`list_firewalls` 改為一次涵蓋 OPNsense / pfSense / FortiGate（只回其中一種的話，模型會拿半份清單當成全部去回答）；新增 `list_dhcp_ranges`（各整合同步回來的 DHCP 發放範圍）、`list_fortigate_policies`、`list_fortigate_addresses`、`list_ai_findings`。系統提示詞也補上憑證集中保管與派送、DHCP 範圍與巡檢發現的說明。

### 修正

- **BIND 9 整合完全無法運作**（客戶回報，v0.5.129 起）：接上去、狀態顯示啟用中、同步也不報錯，但 DNS 記錄永遠是 0 筆。兩件「存了卻沒生效」的事：
  - **zone 清單沒有輸入欄位**。DNS 協定沒有「列出所有 zone」的方法，同步只認明列的 zone，而畫面上根本沒得填，於是一次 AXFR 都不會發生。現在設定頁多了「Zone 清單」（含反解 zone），沒填時同步會**明確報錯**，而不是安靜地跑出 0 筆。
  - **TSIG 金鑰沒有被拆解**。畫面提示輸入 `algorithm:keyname:base64key`，後端卻把整串當成密鑰、金鑰名稱另外去別處讀（那裡從來沒被寫入）→ 金鑰名稱永遠是空的 → 等於沒設 TSIG → BIND 拒絕 AXFR。現在會照提示的格式拆開。
  - 順帶修掉：BIND9 的設定原本只在「有使用者名稱或有 TLS 驗證選項」時才會被寫進 extra_config，而這兩個 BIND9 都沒有，所以連 zone 清單都會被丟掉。

- **一次把整份清單送給模型 → 超出上下文被截斷 → 模型回一篇散文，畫面上卻像「跑完了，沒發現問題」。** 正式環境 360 筆 IP 約 75,000 字元，遠超過 `num_ctx=16384`；Ollama 會安靜地把提示詞前段截掉，模型收到半截輸入，於是寫了一篇「網路環境總覽」回來。三處一起修：資料依上下文長度**切批**送、對 Ollama 指定 `format=json` 強制結構化輸出、估算 token 時**中日韓字元以 1 字 1 token 計**（用「4 字元 1 token」估中文會嚴重低估）。
- **執行失敗在畫面上看不出來。** 錯誤只用一閃即逝的訊息提示，而「最後執行」時間照樣更新：兩者加起來看起來就像成功。改成失敗時在頁面上留一則不會自己消失的錯誤，並附模型實際回了什麼。
- **時間欄位型別不合造成的 500**：model 宣告成 naive `DateTime`、資料庫欄位卻是 `timestamptz`，讀取沒事、寫入帶時區的值才炸。影響「忽略巡檢發現」（整個功能不能用）與電路的開通日 / 合約到期日（用 API 帶時區時間會 500）。同時加了一條測試掃過所有 model 的時間欄位，避免下次再犯。

## [0.5.133] - 2026-08-02

### 新增
- **工具 → IP 位址再加三項診斷**，全都不需要任何特權：
  - **TLS 憑證檢查**：顯示對方實際送出的憑證，包括主體、簽發者、效期（剩餘天數依急迫度標色）、SAN、協商的版本與加密套件。它**刻意不先驗證就取回**：自簽、過期、名稱不符的憑證正是最需要看到的時候，因為驗不過就拒絕顯示反而失去意義。是否通過系統信任庫、名稱是否相符、是否自簽都各自獨立成欄，而不是全部塌成一句「失敗」。
  - **HTTP 檢查**：狀態碼、完整轉址過程，以及值得一看的標頭（Server、Content-Type、HSTS）。
  - **批次反向 DNS**：一次看出網段裡哪些位址有 PTR、哪些沒有，並給出計數。逐台查太瑣碎，瑣碎到大家乾脆不查。
- **裝置詳細資料頁現在會顯示它是不是 DHCP 伺服器**，並以提示說明是名下哪一個位址帶這個角色。這個旗標本來就存在、IP 清單也早就在顯示，唯獨看裝置時毫無線索：同一台主機在不同頁面講的話不一樣。
- 同一組角色標籤（閘道、DHCP 伺服器、在 DHCP 範圍內）也補到 IP 詳細資料頁：它原本顯示得比「點進來之前那張清單」還少。

### 修正
- **連線診斷不再一半兩欄一半一欄。** 每一項都會產生結果表格，半欄寬度根本不夠：TCP 卡片把 `Connection refused` 折成了 `Connectio n refused`。現在一律整列，儲存格也不再從字中間斷行。上方的計算工具維持兩欄：那是精簡的鍵值小工具，**一致地不同**比勉強對齊更好讀。

## [0.5.132] - 2026-08-02

### 新增
- **憑證派送支援 WinRM、遠端桌面與 LDAPS。** WinRM 在這裡特別有意義，因為 **jt-ipam 自己就是 WinRM 的客戶端**（Windows DNS / DHCP 整合走 5986）：那些主機換上正式憑證之後，jt-ipam 這端才能把 TLS 驗證打開，而不是一直關著。兩者都已在實體 Windows 主機驗證，並用 `openssl s_client` 從外部確認，而不是採信代理自己的日誌。
  - 遠端桌面的 thumbprint 存在 WMI 而不是 http.sys，所以該 profile 寫進 WMI 後再以 TLS 確認。**探測失敗不會直接觸發還原**：會先把設定值讀回來比對，因為「遠端桌面根本沒啟用」和「設定失敗」是兩回事。
  - LDAPS 讀的是服務存放區 `NTDS\My` 而非 `LocalMachine\My`，憑證放進一般存放區對它毫無作用。`store` profile 現在可指定目標存放區，寫進 NTDS 後並以 rootDSE 的 `renewServerCertificate` 操作請網域控制站重新載入（否則它會繼續用舊憑證直到自行輪替）。**這條路徑沒有實機驗證**（需要網域控制站）；IIS、WinRM、遠端桌面則有。
  - WinRM 拒絕憑證時代理會講出原因：憑證的 CN/SAN 必須含這台主機的名稱，且要有「伺服器驗證」EKU。原始的 `WSManFault` 完全看不出這件事。

- **UDP 埠探測，三態呈現而非二元。** UDP 沒有交握，「沒有回應」證明不了任何事：可能開著但不回應、被防火牆丟棄，或封包遺失。把它顯示成「開啟」就是安靜地說謊，所以它自成一態，交給使用者判斷。「確定關閉」是收到 ICMP port unreachable（用 connected UDP socket 就抓得到，不需要 raw socket）。53 與 123 會送真實的 DNS 查詢與 NTP client 封包，收到協定回應（並解讀成 `DNS NOERROR`、`NTP stratum 3` 之類）才算確定開啟。

### 修正
- **`upgrade` 從來不安裝作業系統套件，所以既有部署升級後會拿到新功能卻沒有讓它能動的執行檔。** 0.5.131 加的 ping 與路徑追蹤只有全新安裝才會裝到相依套件。現在兩條路徑跑同一個檢查，只補缺少的、且失敗不中斷升級。
- 版本資訊（管理）新增「選用相依」清單與安裝狀態，缺套件在這裡就看得到，而不是等使用者回報「按了沒反應」。
- 外部指令的輸出在寫進回報欄位前會先精簡：在地化的 `WSManFault` 加上 PowerShell 錯誤記錄長達數百字，真正的訊息反而被埋掉。

## [0.5.131] - 2026-08-02

### 新增
- **TWNIC 匯入實作完成**（原本只是一行「規劃中」）。兩個註冊管理機構現在都改為透過 RDAP 線上查詢：RIPE 直連，TWNIC 走 APNIC（台灣網段會被自動轉到 TWNIC 自己的資料庫；APNIC 是台灣的權威來源，TWNIC 是其下的國家級註冊管理機構）。寫入前會先顯示登記資料：網段名稱、國別、位址範圍、配發類型、聯絡人、備註，以及這份資料是從哪個網址查來的。
  - **RDAP 查不到「handle → 網段」**：APNIC 的 entity 查詢直接回 404，RIPE 就算回 200 內容也不含網段。原本 UI 上的 Handle 欄位承諾了一件協定給不出來的事，已移除；要用 handle 或機構名稱查，改為貼上 whois 輸出（沿用既有解析器）。
  - **RIPE 分頁其實也是壞的**：前端送 JSON、後端要檔案上傳，一律回 422。那兩個欄位從來沒接上任何東西。
- **工具 → IP 位址新增連線診斷**：ping（可一次多個目標並設併發數）、路徑追蹤、TCP 埠連通性。目標可填 IP、主機名稱，或直接給網段（會展開成各個主機）。
  - **完全不經過 shell**：指令以參數陣列執行，目標另外驗證為位址或主機名稱當第二道防線。目標數、併發數、單目標逾時與整體期限都有上限，並對每個使用者限流、每次執行寫入稽核記錄，避免伺服器被當成掃描跳板。
  - 路徑追蹤優先用 `tracepath`：不需特權，而且會回報 `traceroute` 沒有的路徑 MTU。**沒有回應的躍點會列出而不是略過**：藏起來的話路徑看起來像 1→3→5 中間沒東西。時間不夠時會回傳已經探到的部分，而不是整個丟掉。
  - TCP 埠測試往往比 ping 有用：擋 ICMP 的主機 ping 不通，但你真正要用的那個埠是通的。

### 修正
- **IP 衝突清單一個 MAC 位址都沒顯示。** 渲染邏輯用「這個陣列的元素有沒有 `last_seen_at`」判斷它是不是位置資訊，而 MAC 項目也有這個欄位，於是被拿去畫「裝置/埠」欄，那個物件兩者皆無，結果整張表都是破折號，而報告存在的唯一理由（哪幾個 MAC）反而沒畫出來。
- **衝突現在看得懂了。** 每個 MAC 會帶出 OUI 廠商，並標示本地管理位址。實機資料上 133 個衝突 MAC 有 64 個是本地管理（虛擬機、容器、手機 MAC 隨機化），所以「真實 MAC ＋ 隨機 MAC」多半是同一台裝置換了位址，不是兩台在搶。四個異常類別也都加上「這是什麼、為什麼會出現」的說明。（廠商查詢一開始還寫錯：`vendor_map()` 的 key 是正規化後的 6 碼前綴而非完整 MAC，導致每一筆廠商都是空的，不會報錯，只會靜默顯示未知。）
- `detect_ip_conflicts` 直接回傳 asyncpg 對 INET/MACADDR 欄位產生的物件而非字串（已知地雷 #10）。

## [0.5.130] - 2026-08-01

### 變更
- **Windows 憑證派送的支援範圍明訂為 Windows Server 2019 以上**，不再支援 Server 2016。交給代理的 PKCS#12 仍維持 PBESv1-SHA1-3DES，但理由換了：它是 Windows CryptoAPI 全版本都吃的形式，而這裡的加密其實保護不到任何攻擊者搆得著的東西，因為這個 PFX 是每次請求即時產生、用只存在記憶體的隨機密碼加密、匯入後立刻丟棄，**從不落地**。拿一條確定可用的路徑去換一個保護不到東西的演算法強度並不划算。（已在實機確認：現行版本的 Windows 兩種加密都匯得進去，所以這是相容性下限而不是限制。）

### 修正
- **儀表板每張卡片的標題都補上 icon，而且 icon、標題、計數標籤現在對齊了。** 原本只有可用性追蹤那張有 icon，看起來像外掛上去的而不是頁面的一部分。沒對齊是因為那個標題用了會把每個子項各自包起來的間距元件，18px 的 icon、一行文字、22px 的標籤三者各自貼著自己的基線。現在卡片標題統一走一個共用的小元件、由**單一條 flex 規則**決定對齊，而不是每張卡片各排各的：十張實測偏移 0.01px。

## [0.5.129] - 2026-08-01

### 修正
- **Windows 排程漏了讓 Linux timer 可靠的那幾個設定。** bash 代理是 `Type=oneshot` 的單元、由 systemd timer 帶起來，timer 上設了 `RandomizedDelaySec=600`（抖動）與 `Persistent=true`（錯過補跑）；Windows 排程兩個都沒有，等於所有主機會在同一秒打伺服器，而且主機關機錯過的那次就直接消失。現在補上 `-RandomDelay 10 分鐘` 與 `-StartWhenAvailable`。
  - 另外兩個來自工作排程器的預設值，systemd 沒有對應而且在這裡是錯的：它**預設拒絕在電池供電時啟動，切換到電池還會把執行中的工作停掉**，於是筆電、或是有回報電池的虛擬機會默默跳過續簽。兩者都已關閉。`ExecutionTimeLimit` 也收到 1 小時（預設 3 天，久到足以讓一次卡住的執行擋掉後面每一次）。
  - 順帶說明這個常被問到的點：代理做成**排程而不是 Windows 服務，是因為 Linux 端本來就是排程**（一個由 timer 定時叫起來、跑完就結束的程序，不是常駐 daemon）。做成服務等於要自己寫 sleep 迴圈常駐，沒有好處。

## [0.5.128] - 2026-08-01

### 修正
以下都是把新的 Windows 代理放到**實體 Windows 11 + IIS 主機**上跑才發現的，紙上看不出來：其中兩個是「宣稱成功但其實什麼都沒做」。

- **同一張憑證的第二個部署會被靜默跳過，還回報成功。** 部署狀態只用「憑證＋profile」當鍵，所以一台主機上同一張憑證用在兩個繫結（例如 443 上兩個 SNI 站台）時，只有第一個會被更新，第二個永遠被當成「已是最新」：續簽後默默過期，回報卻是 ok。現在狀態鍵另外包含「這個部署與別人不同之處」（`iis` 是繫結、`files` 是輸出路徑）。**已上線的 bash 代理有一模一樣的缺陷**（手動模式把同一張憑證寫到多個路徑），一併修正（代理 0.4.174）。舊版寫下的狀態仍然採用，但只限沒有可區分目標的部署。
- **一台主機有多個 IIS 站台時，SNI 繫結從來沒有被裝上憑證，卻回報成功。** 判斷「要的憑證是不是已經綁好了」原本是靠開一條 TLS 連線來看，但**還沒註冊憑證的 SNI 繫結，一樣會被同一個埠上的非 SNI 萬用繫結回應**。當那張後備憑證剛好就是要部署的那一張，代理就判定已經綁好、回報 ok、狀態記成完成，而 `netsh http show sslcert` 上那個主機名稱其實一筆註冊都沒有。現在改成直接問 http.sys 這個**特定繫結**的狀態，且比對的是 40 位十六進位的指紋值，不看 netsh 那些會被在地化的標籤。
- **Windows 安裝程式根本註冊不了排程工作。** `schtasks /TR` 把整串指令當成單一引數，它的引號規則會弄壞任何含空格的路徑，而預設安裝路徑 `C:\Program Files` 必定含空格。改用 `Register-ScheduledTask`（引數字串原樣傳遞）。執行身分改用 SID 指定而非名稱 `SYSTEM`（名稱是在地化的）。
- IIS 部署失敗且原本沒有已繫結憑證時，會在沒有站台回應的連接埠留下 http.sys 註冊；現在會收回，失敗不留痕跡。
- 設定檔缺漏或不存在時會噴出整段 PowerShell 堆疊追蹤把真正的訊息埋掉；現在只印一行可讀訊息並以 2 結束。

## [0.5.127] - 2026-08-01

### 新增
- **憑證派送支援 Windows / IIS**，新增 PowerShell 代理（`agent/jt_ipam_cert_agent.ps1`）與既有的 bash 代理並存。只需要 Windows Server 2016 以上內建的 PowerShell 5.1：不裝模組、不需要 Python 或 OpenSSL。
  - IIS 不從檔案讀憑證，它綁的是 Windows 憑證存放區裡的憑證（以 thumbprint 指定）。所以代理不是「寫檔 → 測設定 → 重載」，而是**匯入憑證 → 換上 HTTPS 繫結 → 實際開一條 TLS 連線看送出來的到底是哪張憑證**：不是預期的那張就把舊的綁回去。用「觀察到的結果」而不是「指令的回傳碼」來驗證，順帶也不必去解析 `netsh` 的輸出（那是會被在地化的）。
  - 交給 Windows 的 PKCS#12 刻意用 **PBESv1-SHA1-3DES** 加密。函式庫預設的 PBESv2/AES-256-CBC 在 Server 2016/2012R2 的 CryptoAPI 匯不進去，而且錯誤訊息是誤導的「密碼不正確」。代理每次執行自產一組隨機密碼且只留在記憶體，私鑰不會為了匯入而落地。
  - 三種派送方式：`iis`（匯入 + 換繫結）、`store`（只匯入，給 Exchange/RD 閘道/自家程式自行指定 thumbprint）、`files`（把 PEM/PFX 寫到指定路徑再跑一個指令）。私鑰檔的權限收成只有 SYSTEM 與系統管理員，而且是用 well-known SID 而非群組名稱設定：群組名稱在非英文版 Windows 是在地化的，用名稱比對等於誰都沒授權。
  - `jt-ipam-cert-agent-installer.ps1` 會註冊每日執行、以 SYSTEM 身分跑的工作排程，並支援 `-Uninstall`。代理也和 bash 版一樣會對 server 自我更新。
  - 憑證派送代理頁新增 Linux/Windows 切換，會連帶改變安裝指令、支援的作業系統清單、派送方式選項與設定檔產生器。「最新代理版本」會同時顯示兩支代理的版本（它們各自演進）。

### 變更
- `GET /cert-agents/bundle/raw?part=pkcs12` 可帶 `X-Pfx-Password` 標頭，帶了就同時選用 Windows 相容的 PKCS#12 加密。不帶時行為完全不變（不加密），既有的 jetty 用法不受影響。

## [0.5.126] - 2026-08-01

### 修正
- **儀表板可用性追蹤：在挑選視窗一打字搜尋，已加入的 IP 就變成一長串 UUID。** 搜尋會把整份選項清單換成搜尋結果，已選那筆的選項因此消失：沒有選項可對照，下拉元件只好把原始值（UUID）直接畫出來。現在已選項目會用本地快取保住顯示文字，並一律併回選項清單。若某個 IP 已無法存取，會明確標示而不是丟出 UUID。

## [0.5.125] - 2026-07-31

### 新增
- **儀表板的可用性追蹤區塊**：佔整列全寬，可自行挑選要追蹤的 IP（最多 30 個），把它們的 90 天長條上下對齊排在一起，各自標示正常運作百分比，點列可直接跳到該 IP。選擇的清單存在既有的通用 `user_preferences.pinned` 對照表裡（跟著帳號走、換瀏覽器也保留），**不需要改資料庫結構**。
  - 背後是新的 `POST /api/v1/addresses/uptime/batch`，不論要幾個 IP 都只打兩次 DB：逐一呼叫單一 IP 的端點 30 次會變成 60 趟往返。它回的是**每個 IP 各一條**（與裝置端點不同，那支是把整台裝置合併成一條），保留你排的順序，而且**看不見的 IP 會直接略過而不是報錯**，權限變動時區塊不會整個壞掉。
  - 誠實原則與詳細資料頁的長條一致：沒有上線偵測來源的 IP 整條灰，百分比顯示破折號而不是 0% 或 100%。

## [0.5.124] - 2026-07-31

### 修正
- **PVE 帳號啟用兩階段驗證後無法連主控台**（GitHub issue #23，由 @kelp45705753-bit 回報）。Proxmox 對啟用 TFA 的帳號，`/access/ticket` 回的是 **HTTP 200** 加一張**挑戰票證**（`{"ticket": "PVE:!tfa!…", "NeedTFA": 1}`）而不是錯誤。程式把它當成正常 ticket 收下，於是失敗要等到開 websocket 時才浮現，而且訊息完全看不出真正原因。現在登入會辨識出挑戰票證，並用 `tfa-challenge` 加 `password=totp:<驗證碼>` 換到真正的 ticket；沒帶驗證碼時回一個專屬的 `tfa_required`，讓主控台跳出 6 位數輸入欄，而不是掉進一個看不懂的錯誤畫面。驗證碼錯誤或逾時也會照實說明，不會再拿著挑戰票證去連線。沒有啟用 TFA 的帳號維持單次請求，不受影響。

### 變更
- 用詞：程式註解與繁中變更記錄中的「詳情」改為「詳細資料」、「膠囊」改為較平實的說法（台灣慣用）。

### 附註
- 兩階段驗證的換票流程依 Proxmox 官方文件實作，但**沒有啟用 TFA 的實機 PVE 帳號可以驗證**；單元測試涵蓋了挑戰票證、成功換票、驗證碼錯誤，以及未啟用 TFA 的原有路徑不受影響。

## [0.5.123] - 2026-07-31

### 修正
- **從未中斷過的 IP 被畫成「未監測」。** 長條原本純粹由 `effective_status` 的轉換記錄重建，但一個從加入以來就沒斷過的 IP **根本不會產生任何轉換**：於是整條灰，即使它上方的欄位明明寫著「上線、30 秒前剛出現」。**「沒有轉換」不等於「沒在監測」**。重建現在會一併看 IP 目前的狀態與 `last_seen_*`：有存活來源、且視窗內沒有任何轉換時，用目前狀態從「IP 加入時間」起回填（更早之前仍然是未知）。兩個真實的線上 IP 從 90 天全灰變成 67 天全綠、100%。
- **持續一個月的離線看起來像一個月的零星中斷。** 原本只要當天有中斷就一律塗橘，所以一個 7 月初就離線的 IP 會變成 29 格一模一樣的橘色。現在把每日狀態分開：**橘＝當天有斷也有通**（真正的中斷時段）、**紅＝整天都不通**。同一個線上 IP 現在顯示 29 格紅、2 格橘，這才是實際發生的事。

### 變更
- 長條改為直角（不再是兩端半圓的圓角），滑鼠移上去變成手指游標（每一格都有 tooltip）。

## [0.5.122] - 2026-07-31

### 新增
- **IP 詳細資料頁與裝置詳細資料頁的存活狀況長條圖**：90 天 status page 式長條，綠＝正常、橘＝當天曾中斷、灰＝無資料。裝置的長條會合併它名下所有 IP：**任一 IP 當天中斷就標中斷**，所以單一介面掛掉仍然看得見。
  - 資料庫裡沒有 per-IP 的時序取樣，所以每日狀態是從 `ip_change_log` 既有的 `effective_status` 轉換記錄**重建**出來的：某個狀態會延續到下一筆轉換，第一筆轉換之前一律未知。
  - **沒有資料的日子是灰的，絕不塗綠。** 沒有存活來源（掃描代理或 LibreNMS）的 IP 會是整條灰，那才是誠實的訊號：它代表「沒在監測」，不是「一切正常」。滑鼠移上去會說明原因。
  - **正常運作百分比只計算有資料的天數。** 一個只監測了三天、全部正常的 IP 顯示 100%，而不是被 87 天灰色稀釋、也不是把灰色當成中斷來扣分。分母就寫在數字旁邊，避免被斷章取義。
  - 灰色走 Naive UI 主題變數而非寫死色碼，深色模式下才不會刺眼；綠與橘維持固定色，因為那是狀態語意色，在兩種主題下都讀得對。

## [0.5.121] - 2026-07-31

### 修正
- **FortiGate 的 VPN 同步分不出「沒人連線」與「端點讀不到」。** 兩者都會得到 `ssl_sessions: 0`，因為端點失敗被 `except FortiGateError: continue` 吞掉了。客戶的實機同步回報的正是這個數字，而從稽核摘要完全看不出 SSL-VPN 的解析到底有沒有在運作。現在所有 VDOM 的端點都失敗時，摘要會多帶 `ssl_unavailable`/`ipsec_unavailable`，讓「真的是 0」與「默默失敗」長得不一樣：對一個沒有實機就開發出來的整合，這個區分最要緊。

### 附註
- 感謝客戶把所有同步開關都打開，**FortiGate 現在已對實機驗證過**：VDOM 探索、ARP（454）、DHCP 租約（339）、DHCP 發放範圍（3）、位址物件（632）、防火牆政策（211）、NAT（14）、IPsec 通道（4）。SSL-VPN 連線回報 0；有了上面那個改動，下一次同步就能說清楚那是「沒人連線」還是「端點讀不到」。

## [0.5.120] - 2026-07-31

### 修正
- **稽核記錄的「目標」欄對所有整合都只顯示截斷 UUID。** 客戶實測 FortiGate 時發現那一欄是 `a1b2c3d4…` 而不是整合名稱：同型整合有多台時，稽核根本看不出是哪一台在同步。`_LABEL_REGISTRY` 只涵蓋 14 種物件型別，所有整合、代理、憑證與 API 權杖都掉進「直接顯示 id」的預設分支。已補上 26 種（每一條都驗證過真的指得到對應 model 與欄位），整合列現在也能點進它的設定頁而不只是純文字。並加測試釘住「每條登錄都解析得到」與「整合型別不得缺漏」：新增整合卻忘了登錄的話，會無聲地退回顯示 UUID。

## [0.5.119] - 2026-07-30

### 新增
- **LibreNMS 的 LLDP / CDP 鄰居同步。** LibreNMS 用它的 `xdp` 模組探鏈路層鄰居，jt-ipam 現在把這些鏡像進 `librenms_links`。與既有的 FDB/ARP 推導不同（那是從觀察到的流量學鄰接關係，並用「該埠 MAC 數最少者為 access port」當啟發法），LLDP/CDP 是**對端自己宣告的**，所以交換器之間的 trunk 也能正確畫出來。那正是 FDB 啟發法最不準的地方，因為 trunk 埠上本來就有大量 MAC。對端沒有被監控的鄰居也會保留：那種只帶著 LLDP 通報的 hostname/platform 字串，正是「這個埠接到未納管設備」的線索。逐整合開關（`sync_links`，預設開）、唯讀端點 `GET /api/v1/librenms/links`（全域讀取）、migration 0101。
  - **來源是空的不算錯誤。** 對實機確認過：什麼都沒探到時，`GET /api/v0/resources/links` 回 `404` 且 body 是 `{"message": "Links do not exist"}`。那是合法狀態不是失敗，會當成 0 筆處理，否則一個沒開 LLDP 的環境就會把整輪 LibreNMS sync 弄掛。

### 附註
- **端點路徑對實機確認過，欄位解析沒有。** prod 的 LibreNMS（82 台裝置）`links` 表是空的，沒有真實回應可以驗，所以每個欄位都容錯讀取；LibreNMS 改版換欄位名時只會讓那一欄留空，不會讓整輪同步失敗。欄位名依 LibreNMS 的 `links` schema。`/api/v0/resources/links/all` 不存在，會被當成 `links/{id}` 回 `400`。
- 安裝/升級不需任何改動。

## [0.5.118] - 2026-07-30

### 安全性
- **停用 TOTP 現在需要重新驗證身分（A07）。** `POST /auth/totp/disable` 原本只要有效 session 就放行：任何拿到 access token 的人（XSS、竊取的權杖、未鎖的螢幕、一把不受限的 API 權杖）都能一個請求關掉帳號的 2FA，讓它降回只有密碼。原本有寫稽核，但稽核是偵測不是預防。現在本機帳號要給現行密碼；外部認證帳號（LDAP/OIDC/SAML，本地沒有密碼雜湊）要給當前的 6 位數驗證碼。同一個檔案裡的變更密碼本來就要求現行密碼：正是這個不一致讓我判斷它是疏漏而非設計決定。
- **最後一個有效的 admin 不能再被降權或停用。** `DELETE /users/{id}` 早就拒絕刪掉最後一個 admin，但 `PATCH` 用 `is_admin: false` 或 `is_active: false` 可以達到同樣結果，讓所有人永久進不了管理區（稽核/使用者/整合/系統設定），只能靠伺服器 shell 救回。`PATCH` 現在一樣回 `409`。
- **Webhook 通知改走 SSRF 檢查。** `notify_channels._post` 原本刻意不走 `safe_request`，理由是目標由管理員設定、等同 SMTP 信任模型。但它在非 2xx 時會把回應內容前 200 位元組放進錯誤訊息，而那訊息會顯示在設定頁與 `last_error`：等於給管理員一個「讀取任意內部 URL 一小段回應」的原語（例如雲端 metadata）。現在會先呼叫 `assert_url_safe()`（其他 20 個服務用的同一套檢查），並維持 `follow_redirects=False`。

### 修正
- **`GET /addresses` 的 `total` 洩漏全域數量。** 0.5.116 為區段與子網路修好的同一個缺陷，還留在最大的那張表上：count 查詢帶了子網路/區段/未歸檔等條件，卻從未帶可見性條件，可見性只在分頁後對 rows 生效。受限帳號看到的總數遠大於自己看得到的，而且分頁是壞的。
- **兩支 MCP 工具在重疊網段下處理錯誤。** `switch_port_for_ip` 對 `IPAddress.ip == ip` 沒有 scope 也沒有 `limit(1)` 就 `scalar_one_or_none()`，所以在重疊網段部署下（多客戶共用 `198.51.100.0/24`，本專案的核心情境）會拋 `MultipleResultsFound`、整支工具掛掉。它和 `get_ip_detail` 還都是**先任取一筆才驗可見性**，取到不可見子網路那筆就回「IP 不存在」，即使呼叫者看得到另一個子網路的同一個 IP。兩者現在都改成先把可見範圍套進查詢、再取一筆。
- **權限管理頁無法對機櫃或機房授權。** 它請求的是 `/api/v1/locations/racks` 與 `/api/v1/locations/locations`，但正確路徑是 `/api/v1/racks` 與 `/api/v1/locations`：兩者都被 `/locations/{location_id}` 接走、UUID 解析失敗回 `400`，所以那兩種物件的清單永遠是空的。
- **9 個 i18n key 從未翻譯**，直接以原始 key 顯示：作業頁的觸發方式欄位與它的兩個值、BMC 序列主控台疑難排解的四條、連線管理頁的兩個 MAC 欄位。另外移除兩個只存在於 en-US 的孤兒 key。

### 變更
- **「進階」選單不再顯示背後空無一物的整合檢視。** 防火牆（OPNsense/pfSense/FortiGate）、虛擬化、DNS 記錄、憑證派送，只有在該整合至少設定了一個整合時才出現；否則那些頁面只會顯示「尚未設定」。背後是新的 `GET /system/integration-presence`，只回布林值、掛在全域讀取，所以具全域讀取的非 admin 也能拿到正確選單。

### 附註
- 安裝/升級不需任何改動，也沒有 migration。
- 其中兩項是靠「在真實瀏覽器把每個路由用兩種語系都渲染一遍」找到的，另外兩項是針對先前版本已經被咬過的缺陷模式做掃描找到的。`vue-tsc`、ESLint 與正式建置都抓不到這一類問題。

## [0.5.117] - 2026-07-30

### 修正
- **FortiGate 的「測試連線」對不可達設備會像凍住約 100 秒。** 診斷是循序跑 10 個端點探測，所以遇到連不到的設備（IP 填錯、防火牆把封包丟掉，正是第一次設定最常遇到的情況）時，每支都等滿自己的 10 秒逾時然後累加。這些探測是彼此獨立的 GET，改成並行後實測 11.9 秒（原本約 100 秒），而且每支端點仍各自回報結果。這是實際在瀏覽器按下按鈕才發現的，不是看程式碼看出來的。
- **權限錯誤把自己講成連線失敗。** 用沒有全域讀取的帳號打開全域基礎設施頁面（例如 VLAN）時，畫面彈出「連線失敗，請稍後再試」：後端其實正確回了 `403`、沒有洩漏任何資料，但這個訊息會讓使用者以為系統壞了，而不是自己沒有權限。現在 `403` 在 API client 集中在地化，而原本 48 處「不分原因一律報連線失敗」的 `catch` 改為優先顯示後端訊息（新增 `apiErrMsg()` helper），權限與驗證類錯誤不再被貼錯標籤。
- **VLAN 頁的寫入按鈕沒有對唯讀帳號反灰**，與同類的 VRF/NAT/實體層頁面不一致：沒有寫入權限的使用者點得開新增表單，送出才失敗。已把 `can_edit` 接到兩個新增鈕、兩個編輯鈕與兩個刪除確認上。

### 附註
- 0.5.116 裡不採納的 `can_edit` 反灰，指的是**純 admin 頁**，那裡它確實是死程式碼（能打開的必然是 admin，而 `can_edit` 對 admin 恆為真）。VLAN 只要有全域讀取就打得開，所以那裡的反灰是有意義的：這一版修正了先前那個判斷。
- 安裝/升級不需任何改動，也沒有 migration。

## [0.5.116] - 2026-07-30

**安全公告**（2026-11-05 發布）：[GHSA-75w9-p7q7-7c25](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-75w9-p7q7-7c25)、[GHSA-m2gg-gf9p-v54p](https://github.com/jasoncheng7115/jt-ipam/security/advisories/GHSA-m2gg-gf9p-v54p)

### 安全性
- **API 權杖的 `scopes` 現在真的生效了。** 這個欄位一直存在、也可以填，但**整個程式庫從來沒有任何地方讀取它**：填了 `scopes: ["read"]` 的權杖照樣能刪子網路，因為權杖單純繼承擁有者的完整 RBAC 權限。現在唯讀權杖遇到 `POST`/`PATCH`/`PUT`/`DELETE` 一律回 `403`，三個會接受 `jt_` 權杖的地方都補上了：REST API、phpIPAM 相容層，以及 MCP（JSON-RPC 永遠是 `POST`，所以改走它既有的唯讀模式）。
  - `scopes: []` 仍然代表不限制，所以**既有權杖不會失效**。
  - 建立時填其他 scope 值（`write`、`subnets:read`…）現在會被拒絕回 `422`，不再默默收下卻不執行。
  - 例外：`DELETE /api/phpipam/<app>/user/`（撤銷自己的權杖）對唯讀權杖照樣放行，那是降權、不是異動資料，擋掉會讓老腳本的「登入 → 查詢 → 登出」流程斷在最後一步。
  - `object_filters` 目前**仍不生效**。要限制權杖只能碰特定物件，請另建低權限使用者、用 RBAC 授權指定物件，再以該帳號建立權杖。這個欄位現在在 API schema 與介面上都明確標註為保留欄位。

### 安全性
- **近期新增功能的 RBAC 稽核：修好 6 個真漏洞。** 下面每一條都先對照程式碼驗證過才動手。
  - **GraphQL 是一個 RBAC 從來沒跟上的平行 API 表面。** 它不是 FastAPI 路由，不會出現在 dependency 樹掃描裡，差點整個漏掉。三個 resolver 完全沒有授權檢查：`devices`（任何已登入帳號可列舉全部裝置）、`vlans`（繞過守著 `GET /api/v1/vlans` 的 `require_global_read`）、`trace_ip`（ARP/FDB 反查，把任意 IP 解析到它所在的交換器與連接埠）。三者現在都套上與 REST 相同的檢查，透過與 `require_global_read` 完全一致的 `_assert_global_read()`。
  - **地點的 IDOR**：`GET /locations/{id}` 與 `GET /locations/{id}/floorplan` 只要求**認證**，所以任何已登入帳號憑 id 就能讀任何地點、下載任何機房平面圖。兩支現在都要 `require_object_perm("location", "read")`。系統性掃過所有逐物件詳細資料端點，確認缺口只有這兩支。
  - **`total` 洩漏全域數量**：`GET /sections` 與 `GET /subnets` 是**先分頁再過濾**，而 count 查詢完全沒有可見性條件，所以受限帳號會得知全系統有幾個區段/子網路，而且分頁是壞的（每頁回傳少於 `page_size`，有時整頁空白）。兩支都改成**先**把可見範圍套進查詢再分頁，`total` 才是可見筆數。
  - **防火牆唯讀檢視守門不一致**：pfSense 的規則/別名是 admin 專屬，但前端「防火牆 (pfSense)」檢視頁掛在「進階」（不是管理區），所以具全域讀取的非 admin 看得到選單卻撞 403。FortiGate 從另一個角度有同樣的缺陷：它的檢視頁要用 `GET /fortigate` 列舉防火牆，而那支掛在 admin router 上。兩邊現在一致拆開：已同步的讀取資料與整合清單為 `require_global_read`，異動與即時連到設備抓取（`GET /pfsense/{id}/nat`）維持 `require_admin`。放寬前先確認兩個 read schema 都不含權杖（`has_key` 只是布林旗標），並加測試釘住。
- 新增 10 個回歸測試，並逐一反向驗證：拆掉對應的修正，該測試就會變紅。這一步抓到測試本身的缺陷：`total` 的測試原本用零權限帳號，會在 count 查詢執行前就短路，根本測不到那個洩漏；現在改用**部分可見**（3 個物件授權 1 個）。

### 附註
- 稽核有 3 項結論經查證後**不採納**：`/customers/{id}/summary` 沒有洩漏（對客戶的 read 本來就會向下繼承到旗下 section/subnet/IP/裝置，已用測試釘住繼承表）；`/vlans` 與 `/vrfs` 是 `require_global_read` 而不是 `require_admin`；側邊選單早就會對無全域讀取的帳號隱藏 VLAN/VRF/NAT。
- 「整合管理頁要加 `can_edit` 反灰」也不採納：那些路由都是 `meta: { admin: true }`，而 `can_edit` 對 admin 一律為真，加了是死程式碼。

### 新增
- **API 權杖管理介面**（使用者選單 → API 權杖）。以前只能用 JWT 呼叫 API 才建得出權杖，根本沒有對應頁面，要發一把權杖給客戶很不方便。現在可列出自己的權杖（狀態/權限範圍/到期/最後使用）、建立時選唯讀或不限制、建立完成一次性顯示明文並附複製鈕與可直接貼上的 `curl` 範例、撤銷前二次確認。
- **GitHub Pages 上的 API 使用手冊**（`docs/api.html`，雙語，已掛進站台導覽）：權杖認證與權限範圍、通用慣例與分頁、錯誤與狀態碼對照、權限模型如何影響回傳結果、核心資源（區段/子網路/IP 位址/裝置）的參數表與 `curl` 範例、約 500 條路由依分類的完整索引、phpIPAM 相容 API、Graylog DSV 查表、MCP、代理協定、速率限制、CORS，以及怎麼取得 OpenAPI 規格。

### 修正
- **`DHCP_SOURCE_TYPES` 已經過期**：FortiGate 早就在往 `dhcp_pool_ranges` 寫 `source_type="fortigate"`，但這個常數還只列 opnsense/pfsense/windows_dhcp。因為沒有任何程式在讀它，執行期沒壞掉，但它是「這張表有哪些來源」的唯一書面依據，而它默默漂走了。已補上 `fortigate`，並加一個測試去掃 service 層所有 `source_type=` 字面值，只要有沒登錄的（或登錄了卻沒人用的）就紅，讓它不能再漂。
- FortiGate 的刪除測試原本**自己重寫一份**端點的清理 SQL，而不是去跑那段真正的邏輯：端點若漏清共用的 `dhcp_pool_ranges`/`nat_translations`，測試照樣會綠。已把清理抽成 `cleanup_shared_rows()`，測試改打真正的函式。
- 用詞：把繁中變更記錄與程式註解裡殘留的「前綴」一律改成「首碼」（台灣慣用），描述這項用詞變更本身的條目維持原樣。

## [0.5.115] - 2026-07-29

### 新增
- **FortiGate 整合（Beta）**：與 OPNsense、pfSense 並列的獨立整合，各自保有自己的設定與同步。透過 FortiOS REST API 讀取（**只執行 GET，不會更動防火牆上的任何設定**），並支援**多 VDOM**（可自行列出或自動探索；非 VDOM 模式的設備退回 `root`）：
  - **DHCP 租約**與 **ARP** 只標記既有位址（`in_dhcp_lease`、MAC、主機名稱），**絕不自動新建位址**，與其他防火牆整合一致
  - **DHCP 發放範圍**寫入共用的多來源範圍表，來源標為 `fortigate`
  - **IPsec 站對站通道**寫入既有的 VPN 通道表；**SSL-VPN 連線**則標記其配發到的通道 IP
  - **NAT**（VIP → DNAT/port forward、IP pool → SNAT）併入既有 NAT 規則頁，可用「FortiGate」來源篩選
  - **防火牆政策**與**位址物件/群組**鏡像進各自的資料表，並提供可依 VDOM 篩選的唯讀檢視頁
  - **測試連線**會逐端點做連線診斷（哪些端點讀得到、各幾筆），方便快速看出不同 FortiOS 版本的欄位差異
- 已將 `fortigate` 登錄為主機名稱與 MAC 的來源，可納入既有的來源優先序設定。

### 附註
- 認證使用 `Authorization: Bearer` 標頭。刻意不採用 `?access_token=` 網址參數形式：該形式屬 PSIRT FG-IR-24-268 範圍，且自 FortiOS 7.4.5/7.6.1 起預設停用。另外 FIPS-CC 模式不支援 API token，錯誤訊息會明確提示這點。
- 開發期間**沒有實機可測**：端點路徑與欄位名依官方文件，且所有欄位一律容錯解析，因此 FortiOS 版本差異只會讓「該項抓不到資料」，不會拖垮其他同步。故標示為 **Beta**：請用連線診斷對實機確認。
- **安裝/升級不需任何改動**（無新套件、無新服務、無新系統套件）。後端需連得到 FortiGate 管理介面；設備位於私有網段時需啟用 `OUTBOUND_ALLOW_PRIVATE`。


## [0.5.114] - 2026-07-29

### 修正
- 繁中選單：Windows DHCP 補上「整合 」首碼（「整合 Windows DHCP」），與同區塊其他整合項目一致。


## [0.5.113] - 2026-07-29

### 新增
- **pfSense 現在也能同步 DHCP 發放範圍**（原本只有租約）：獨立的逐防火牆開關（pfSense 的 DHCP 設定仍留在 pfSense 自己身上）。透過 pfSense REST API 讀取各介面的 DHCP 設定與額外位址集區。在此之前只有 OPNsense 會產生發放範圍，因此純 pfSense 環境的使用者從來看不到位址上的「在 DHCP 範圍內」提示。
- **Windows DHCP Server 整合（Beta）**：一個獨立的整合，有自己的設定頁，透過 WinRM + PowerShell 唯讀同步 scope（發放範圍）與租約（`Get-DhcpServerv4Scope` / `Get-DhcpServerv4Lease`；只執行 `Get-*` 指令，不會更動 DHCP 伺服器上的任何設定）。租約只會標記既有位址（`in_dhcp_lease`、MAC 與用戶端註冊的主機名稱），**絕不自動新建位址**，與 OPNsense/pfSense 的行為一致。`windows_dhcp` 已登錄為主機名稱與 MAC 的來源，可納入既有的來源優先序設定。走既有的同步排程；**不需要新的服務或系統套件**（`pywinrm` 早已是相依）。

### 變更
- 三個來源的 DHCP 發放範圍改存在同一張以「來源」標記的衍生表，取代原本外鍵寫死 OPNsense 的作法。**各整合仍各自保有自己的設定與同步，且只會清除自己的資料列**：這只是共用的資料存放處，不是統一的「DHCP 伺服器」抽象層。新增來源中立端點 `GET /api/v1/dhcp-ranges`（需全域讀取權）；原本 OPNsense 專用的路徑仍可用，只回 OPNsense 的資料。

### 附註
- pfSense 的端點已對實機確認（列表端點是**複數**的 `/api/v2/services/dhcp_servers`；單數形需要 id）。欄位名依官方套件文件並採容錯解析，因此 pfSense 版本差異時會退化為「抓不到範圍」，不會拖垮其他同步。
- Windows DHCP 需要後端連得到 WinRM（預設 5986/HTTPS）。若伺服器位於私有網段，另需啟用 `OUTBOUND_ALLOW_PRIVATE`，與既有的 Windows DNS 整合相同。


## [0.5.112] - 2026-07-29

### 資安
- **清掉前端相依套件警示（15 個 Dependabot 警示修掉 13 個）**：`axios` 1.16.0 → **1.18.1**（一次修掉九項：攔截器設定複製後沿用繼承的 proxy、多個原型污染破口、`maxBodyLength` 繞過、`formDataToJSON` 遞迴 DoS、`NO_PROXY` 繞過）；`postcss` → **8.5.24**（source map 路徑穿越）；`js-yaml` → **5.2.2**（merge key 二次方 CPU）；`brace-expansion` 依主版本各自鎖到有修補的版本（1.1.17/2.1.3/5.0.8）。這幾個之中只有 `axios` 會進瀏覽器 bundle。
- 另有 2 個 `brace-expansion` 警示**列為已接受風險**：該 advisory 認定唯一修補版是 5.0.8，1.x/2.x 這兩條線永遠不可能滿足；而強制升到 5.x 會打壞 `minimatch@3`（`expand is not a function`，連帶 ESLint 直接掛掉）。這兩條路徑都只在開發相依（`eslint`、`@vue/test-utils`），正式 bundle 內並不存在此套件。


## [0.5.111] - 2026-07-26

### 修正
- **沒裝 guest agent 的 Proxmox VM 一直抓不到主機名稱**：PVE 無法回報 VM 的 IP 時（沒裝 qemu-guest-agent、又不是 LXC、也沒有 cloud-init `ipconfig`），同步會整段跳過 IPAM 對應，因此 PVE 的 VM 名稱從未被記成主機名稱觀測，`primary_ip_id` 也一直是空的（連帶讓 PVE 主控台的 IP→VM 解析失效）。現在改為退而用 VM 網卡的 MAC，去比對 jt-ipam 已知的 IP（掃描代理/ARP 學到的）。只比對既有位址、絕不新建；同一個 MAC 對到多筆（例如重疊網段）視為不明確，寧可略過也不亂猜。
- **在 DHCP 發放範圍內設固定 IP 卻被標成「DHCP」**：原本「真的有租約」與「只是落在發放範圍內」共用同一個標籤。現在區分開來：真的有租約仍是橘色 **DHCP**；只是落在範圍內則顯示中性的 **DHCP 範圍**，並在提示中建議設排除或保留，避免日後被配發造成衝突。


## [0.5.110] - 2026-07-24

### 變更
- **虛擬化 → 叢集：即使叢集底下還有同步的 VM 或連著 Proxmox，也能刪除了**（修訂 0.5.109 會擋下的行為），給「決定不接 Proxmox 了」用。刪叢集會連帶清掉底下同步的 VM、VM 網卡與 Proxmox 連線，並一併清掉該連線的加密 token 與排程同步心跳列。你的 IP 位址與裝置不受影響（VM 只是指向它們）。確認框會清楚說明會移除哪些東西。已有單元測試與瀏覽器（Playwright）測試涵蓋。


## [0.5.109] - 2026-07-24

### 修正
- **虛擬化 → 叢集：手動新增的叢集無法刪除**，因為原本沒有刪除端點也沒有按鈕。新增 `DELETE /virt/clusters/{id}`（管理員）與 UI 刪除鈕。為避免誤刪同步資料（VM/Proxmox 外鍵是 CASCADE），若叢集內還有虛擬機、或有 Proxmox 連線，會擋下並顯示清楚訊息；只有空叢集可刪除。


## [0.5.108] - 2026-07-22

### 修正
- 繁中：掃描代理安裝說明文案改用全形標點（逗號/分號/括號），符合專案的中文標點慣例。


## [0.5.107] - 2026-07-22

### 修正
- **雙因素驗證（TOTP）狀態現在會顯示在「安全」頁**：啟用 TOTP 後頁面一直沒顯示已啟用，因為`/me` 沒有回傳狀態、兩顆按鈕又永遠都在。`/me` 現在會回 `totp_enabled`，安全頁顯示目前狀態（已啟用/未啟用）並只出現對應的啟用/停用按鈕，啟用或停用後透過 `/me` 即時更新。並新增瀏覽器 e2e 測試涵蓋「啟用 → 重載 → 停用」完整流程。


## [0.5.106] - 2026-07-20

### 修正
- **儀表板 IPv6/IPv4 容量 KPI 卡顯示 i18n 原始鍵**：IPv6 網段卡（與改名後的 IPv4 容量卡）用到的鍵在語系檔裡不存在，所以直接印出鍵名而非文字。已在中英兩語系補上對應標籤。


## [0.5.105] - 2026-07-17

### 新增
- **裝置類型新增：配線架、PDU、UPS**（issue #21）。LibreNMS 同步現在會抓取原生裝置類型，把 `power` 對應成 UPS/PDU（依廠商關鍵字再細分）、`wireless` 對應成 AP；配線架是被動設備，維持手動建立。裝置類型標籤在全站（清單、編輯視窗、機櫃圖例、儀表板）都已在地化。Migration 0097。


## [0.5.104] - 2026-07-16

### 新增
- **系統匯出/匯入（跨機搬移）**：新增管理頁與 CLI（`app.cli.system_transfer`），可把整台 jt-ipam 透過一份密碼保護（scrypt + AES-256-GCM）、版本化的匯出檔搬到另一台。匯入會保留 UUID，外鍵與逐筆機密的 AAD 都自動成立；機密在匯出時解密、匯入時以目標機金鑰重新加密。支援合併與取代兩種模式並提供試跑預覽，且可向下相容舊版匯出檔。


## [0.5.103] - 2026-07-11

### 變更
- 內部 lint/測試清理：ruff import 排序、移除無用程式碼/匯入（eslint），並更新一個單元測試（新增的 ssh-rsa 用戶端簽章）。無功能變動。本機完整測試全綠：後端 441 測試、vue-tsc、ruff、eslint、migration 至 0096。


## [0.5.102] - 2026-07-10

### 變更
- **儀表板容量：拆開 IPv4/IPv6**，因為加總 IPv6 位址數會得到天文級、沒意義的「總容量」。KPI 現在顯示 **IPv4 可用**（真實、可規劃的數字，加千分位），並在有 IPv6 子網路時另出一張 **IPv6** 卡顯示網段數（位址空間極大、不加總）。用量比也只對 IPv4 算（IPv6 永遠用不完）。


## [0.5.101] - 2026-07-10

### 變更
- 儀表板：「總容量」KPI 改名為 「**IP 總容量**」，明確它是 IP 位址的總容量。


## [0.5.100] - 2026-07-09

### 修正
- **時間顯示成 UTC 而非本地時間**：作業表格（排入/完成時間）、子網路詳細資料與裝置詳細資料的最後上線欄、以及異常偵測明細，原本只把 ISO 的 `T` 去掉、沒轉時區，所以顯示 UTC。改用全站共用的本地時間格式（跟隨觀看者瀏覽器時區），與其他頁面一致。


## [0.5.99] - 2026-07-09

### 修正
- **部分說明文字在正式版顯示空白**：vue-i18n 把 `@`（連結訊息）、`{`/`}`（內插）、`|`（複數）當特殊語法，而有幾段訊息含字面的 `@`（`root@phpipam-host`、`帳號@IP`、`@BotFather`）、`{...}`（JSON 範例）或 `|`（shell pipe）。開發模式只是警告，但正式 build 會丟編譯錯誤、把周邊畫面一起弄空白：最明顯是 phpIPAM 遷移的「操作流程」教學，還有 SSH/RDP/VNC 憑證名稱提示、Telegram/通用 Webhook 通知說明。已把這些字面字元轉義，恢復正常顯示。


## [0.5.98] - 2026-07-09

### 修正
- **phpIPAM 遷移/SSH 通道相容老舊主機 + 更清楚的認證錯誤**：通道現在也提供 `ssh-rsa`（SHA-1）用戶端簽章，讓對端非常舊的 sshd 也接受合法的 RSA 金鑰（否則 asyncssh 只送 rsa-sha2）。「認證被拒」訊息改為明列要檢查項目（authorized_keys、PermitRootLogin、金鑰權限、私鑰與公鑰是否成對）。
- **`device_ports.name` 由 64 放寬到 255**：真實長介面名稱（例：Windows NDIS 過濾介面描述 71 字）會撐爆 VARCHAR(64)，讓 LibreNMS/Proxmox 連接埠同步 StringDataRightTruncation 中斷。同步端也加防禦性截斷（migration 0096）。

### 變更
- 遷移頁一個遮蔽 i18n `t` 的區域變數改名。


## [0.5.97] - 2026-07-07

### 修正
- **作業表格計數審查補完所有同步類型**：Wazuh 同步現在計數正確（`new` → 新增、`fetched` → 總數；原本只抓到 `updated`），明細彈窗也為 DNS/pfSense/Wazuh/Proxmox 同步顯示可讀摘要，不再是籠統一行。所有作業類型（LibreNMS/OPNsense/pfSense/DNS/Wazuh/Proxmox/AdGuard/phpIPAM）現在都顯示實際數字。
- 小修：作業頁「進行中 (0)」分頁的計數前補一個半形空格。


## [0.5.96] - 2026-07-07

### 修正
- **作業表格對 DNS/pfSense/OPNsense 同步顯示「0」**：接續 LibreNMS 那個修正，DNS 同步的 summary（`pulled_zones/pulled_records/hostname_obs`）、pfSense 心跳（`arp/rules/aliases/nat`）、OPNsense 心跳（`mappings`）用的 key 計數彙總不認得，所以即使有撈到資料仍顯示 0。現在都對應到了，並加上退路（總數 = 新增 + 更新），讓任何有資料的同步都顯示有意義的數字。同步本身已驗證確實有撈資料（DNS 7 zones/119 records、pfSense 6 ARP/8 rules、OPNsense 9 筆別名對應）。


## [0.5.95] - 2026-07-07

### 新增
- **`jt-ipam.sh upgrade --force`**：當工作目錄對已追蹤檔案有本機修改（例如被手動改過或前次升級只更新一半的 `scripts/jt-ipam.sh`）時，升級原本會直接中止（"Your local changes would be overwritten by merge"）。現在會偵測到，並在互動模式詢問、或以 `--force` 放棄這些本機修改後繼續。不會動到未追蹤檔案與 repo 外的設定。

### 修正
- **排程 Proxmox 同步在作業表格顯示叢集 UUID**：目標欄原本印出原始 cluster_id UUID，改為顯示叢集名稱（無則退回節點 URL）。
- **UCS DNS 帳密為空時的含糊錯誤**：UCS DNS 伺服器若存成空帳號/密碼，原本會回 UCS 那句難懂的「basic auth credentials are malformed」400;jt-ipam 現在改回可行動訊息，提示你重新輸入 UCS 帳號密碼。


## [0.5.94] - 2026-07-07

### 修正
- **作業表格對 LibreNMS 同步顯示「新增 0/更新 0/總數 0」**：LibreNMS 同步的 summary 是巢狀結構（`{devices:{...}, arp:{...}, fdb:{...}, vlans:{...}}`），但作業表格的計數彙總（與明細彈窗）只讀最上層的純數字，因此即使裝置/ARP/FDB 都有同步，仍顯示全 0。改成會遞迴進巢狀分組，新增/更新/總數正確反映實際同步量，也讓「整合其實有連上、有在運作」一目了然。


## [0.5.93] - 2026-07-06

### 修正
- **LibreNMS ARP 同步打到已不存在的逐裝置路由**：jt-ipam 對每台裝置呼叫 `/api/v0/devices/{id}/ip/arp/all`，此路由在新版 LibreNMS 已不存在，每輪 5 分鐘同步對「每一台」裝置都回 404。結果 ARP 存活證據一筆都同步不到，而且這串 404 會讓 LibreNMS 主機上的 IDS（如 Wazuh）把 jt-ipam 的 IP 判為掃描來源（web-scan/recon 告警）。改用單一全域端點 `/api/v0/resources/ip/arp/all`（一次請求取代 N 次）+ 同一輪 (ip, mac, device) 去重。ARP 存活現在正確同步，誤報告警也停止。


## [0.5.92] - 2026-07-03

### 修正
- **遠端主控台不再因閒置/分頁切背景而斷線**：SSH/RDP/VNC 主控台原本閒置約 60 秒就斷，因為存活判定靠 JS 計時器 heartbeat，而瀏覽器會在背景分頁節流計時器。改為只要 WebSocket 還活著就保持連線（由傳輸層 ping/pong 維持，背景分頁也有效）；只有真正斷線或使用者主動中斷才結束。
- **重新連線沿用已存帳密**：勾「儲存帳密」連線後中斷，在同一分頁按「重新連線」原本又要求輸入帳密（只有整頁重新整理才撿得到已存憑證）。主控台現在把剛存的憑證記到本地，重新連線直接沿用。SSH/RDP/VNC/PVE 皆適用。


## [0.5.91] - 2026-07-03

### 安全
- **Graylog DSV 公開存取權杖改常數時間比對**：token 守門的查詢端點（`/api/v1/lookup/...`，也可經明文 :8088 抓取）原本用一般 `!=` 比對 token，屬 timing side-channel。改用 `hmac.compare_digest`，並以 `surrogatepass` 編碼，讓惡意（非 UTF-8）token 安全被拒而非丟 500。內部資安檢視發現並修正。


## [0.5.90] - 2026-07-03

### 修正
- **連線管理狀態燈（重疊子網路）**：同一 IP 存在於多個重疊子網路（同一台實體機被拆成多筆）時，啟用連線的那筆可能顯示離線，因為掃描/LibreNMS 每個 IP 只 stamp 一筆。連線頁現在會借用「同一 IP、使用者可見範圍內其它記錄」的最新上線時間，讓燈反映實際存活（RBAC 安全：只借用使用者看得到的記錄）。


## [0.5.89] - 2026-07-03

### 新增
- **連線管理的 MAC 與 MAC 製造商欄**：兩欄預設不顯示，可在欄位選擇開啟；製造商由 IEEE OUI 表查出。

### 修正
- **上線狀態彈出時間改本地時區**：IP 狀態燈彈出的 scanner/LibreNMS/DNS 最後上線時間原本顯示 UTC，現在跟隨瀏覽器本地時區（與全站一致）。


## [0.5.88] - 2026-07-03

### 新增
- **作業表格的觸發方式欄（排程/手動）**：排程 timer 現在會為每個整合寫一列滾動心跳（每整合一列、每輪 upsert，不灌爆表格），標記為**排程**，讓排程同步在作業表格看得到、並與**手動**執行區分。先前 timer 直接寫各整合表、不建作業紀錄，導致排程明明有跑、表格卻像凍住。

### 修正
- **DNS 拉取失敗不再顯示「成功 0」**：DNS 拉取遇到硬錯誤（如 UCS UDM 回 HTTP 400）時，現在會如實顯示為失敗作業，而非誤導的「成功、筆數 0」。


## [0.5.87] - 2026-07-03

### 新增
- **SSH 主控台相容老舊裝置**：瀏覽器內 SSH 終端機（含 host key 預覽）現在也會協商較舊的演算法（aes-cbc、3des-cbc、diffie-hellman-group14/group1-sha1、ssh-rsa host key、hmac-sha1），連得上只提供這些的老網路裝置（如 D-Link DGS-1510 switch、老防火牆）。連現代裝置仍優先協商強演算法；真正破掉的 arcfour/blowfish/cast/單 DES 一律排除。


## [0.5.86] - 2026-07-02

### 變更
- **BMC 設定教學補上實測序列主控台重點**。內建教學 + README 疑難排解新增：`console=` **只掛 SOL 那一個埠**（掛多個 `ttyS` 核心可能挑錯→有 login 但沒開機訊息；用 `/proc/consoles` 確認）、用 `/proc/tty/driver/serial` 的 `rx` 找 SOL 埠、`systemd.setenv=SYSTEMD_EMOJI=0` 關掉 OS 開機訊息的 emoji、BIOS Terminal Type 設 VT100+（非 VT-UTF8）免 BIOS 畫面 emoji。


## [0.5.85] - 2026-07-02

### 變更
- 通知設定頁 intro 改寫：講清楚此頁設定的是**對外**管道（選用），App 內的通知（右上角圖示）本來就能用、不需設定（原本「通知不需設定即可使用」在拿掉「站內」後語意含糊）。

### 測試
- pfSense 解析回歸測試（別名 descr 的 `_as_text` 攤平 list；`_valid_ip` 拒絕 `Web_Test` 這類別名）：釘死 v0.5.48 修過的兩個 DataError。


## [0.5.84] - 2026-07-02

### 變更
- **儀表板即時狀態「來源」文字改為依實際設定顯示**：IP 指示計下方的「來源：…」改由實際有設定（enabled）的來源組成（掃描代理/LibreNMS/OPNsense/pfSense），不再寫死「掃描代理 + LibreNMS + OPNsense ARP」。都沒設定時顯示提示。


## [0.5.83] - 2026-07-02

### 變更
- 通知設定頁：**通知矩陣**卡片移到所有管道設定之上（緊接 intro 下方），讓「哪個事件走哪些管道」的總覽排在最前，不再夾在 Email 與其他管道之間。


## [0.5.82] - 2026-07-02

### 新增
- **通用 Webhook 通知管道**：POST `{app, subject, text}` JSON 到自訂 URL（選填 Bearer token 走 Authorization 標頭）；設定表單 + 測試按鈕與其他管道一致。適合串 n8n/自寫端點/內建管道沒涵蓋的系統。


## [0.5.81] - 2026-07-02

### 修正
- **通知管道改並行送出**：已啟用的 webhook 管道改為並行（asyncio.gather），最壞延遲＝最慢單一管道的 timeout，而非各管道相加（避免多個管道慢時拖住 IP 申請/同步流程）。
- **Teams webhook 支援新版 Workflows**：舊式 `{"text"}`（O365 connector）被拒時自動改送 Adaptive Card，讓舊 connector 與新版 Workflows incoming webhook 都能用。


## [0.5.80] - 2026-07-02

### 新增
- **LibreNMS 整合：驗證 TLS 開關**（migration 0094），比照 Wazuh。LibreNMS 用自簽憑證、或以 IP 連線導致主機名稱不符時，關掉即可連線（API 用 `verify=False`）。解決自簽 LibreNMS 的 `transport: ConnectError`，不必再去改 venv 的 certifi 信任清單（升級會被清掉）。預設開啟。


## [0.5.79] - 2026-07-02

### 變更
- 通知用詞：站內通知 → 通知（依台灣慣用，去掉「站內」首碼）。


## [0.5.78] - 2026-07-02

### 變更
- **通知用詞：鈴鐺 → 站內通知**（台灣慣用），涵蓋通知設定頁文案與矩陣欄位；intro 改列出已支援的所有管道（Email＋Telegram/Slack/Teams/Nextcloud/Zulip），不再寫「開發中」。
- docs：TEST_CHECKLIST 補上近期功能點檢；graylog DSV docstring 範例改用 RFC 5737 文件用 IP。


## [0.5.77] - 2026-07-01

### 新增
- **通知管道：Telegram、Slack、Microsoft Teams、Nextcloud Talk、Zulip**，全部實作完成（原本反灰「開發中」）。每個管道在通知設定頁都有設定表單（Token/Webhook 加密儲存）+ 測試按鈕；啟用後會與 Email/站內一起收到矩陣觸發的所有告警（IP 申請、異常、憑證到期/飄移/派送、失聯 IP 提醒）。屬管理者設定的對外連線（信任模型同 SMTP）。


## [0.5.76] - 2026-07-01

### 變更
- **站內通知改為跟隨介面語言**：通知改存 i18n key + 參數（migration 0093）；鈴鐺與通知頁依當前語言渲染（舊通知退回原字串）。涵蓋 IP 申請核准/拒絕/待審、異常告警、憑證到期/飄移/派送、失聯 IP 提醒。Email 仍用預設語言文字。


## [0.5.75] - 2026-07-01

### 變更
- **連線清單 OS 欄改成與 IP 詳細資料頁一致**，共用 `OsCell`：OS 圖示 + 在地化家族名 +（來源）標註，滑鼠移上顯示原始偵測字串；顯示的 OS 是依來源順序算出的有效值（與 IP 詳細資料相同），不再只是掃描代理原始猜測。


## [0.5.74] - 2026-07-01

### 變更
- **連線中斷覆蓋層只蓋顯示區**：不再蓋住上方工具列，「重新連線」按鈕保持完整可見、可點。
- **匯出按鈕加上框線**：與旁邊的「欄位/重新整理」一致（原本是無框 `quaternary`）；透過共用的 `ExportButton` 套用到所有表格頁。


## [0.5.73] - 2026-07-01

### 修正
- **BMC 空白提示文字不再被資訊 icon 蓋住**：上一版收緊行距時連同 alert 左內距（保留給 icon 的空間）一起壓掉了；現在只收上下內距。


## [0.5.72] - 2026-07-01

### 變更
- **掃描代理的 OS 偵測大幅更準（agent 1.7.0）**：OS 探測加上 `nmap -sV`（服務/banner 偵測）+ `smb-os-discovery`，改由 **banner** 推導 OS（SSH `OpenSSH … Debian/Ubuntu`、`Service Info: OS:`、SMB），不再輕信純 TCP/IP 堆疊指紋（對裝置/BMC 常自信地誤判）。`-O` 積極猜測降為最後手段，且當結果是裝置型號（NAS/router/OpenWrt…）而非通用 OS 時直接捨棄：寧顯示未知也不給錯型號。實測：Proxmox Datacenter Manager `HP P2000 NAS`→`Debian`、Windows `XP SP3`→`Windows`、BMC `OpenWrt Kamikaze`→未知。


## [0.5.71] - 2026-07-01

### 新增
- **遠端主控台加上明顯的「連線已中斷」覆蓋層**：SSH/RDP/VNC/noVNC/xterm/BMC 連線中斷時，顯示區中央會蓋一層大字 +斷鏈 icon「連線已中斷」，一眼就看得出斷線；重連後自動淡出移除。所有主控台共用 `ConsoleDisconnectedOverlay`。


## [0.5.70] - 2026-07-01

### 變更
- **連線按鈕改為單純按鈕**：移除分割按鈕右側的下拉箭頭（「另開視窗」選單），SSH/RDP/VNC/noVNC/BMC 在連線清單頁與 IP 詳細資料卡片都改成點一下就開主控台（新分頁）。連線清單列高收緊。BMC 空白提示精簡成一行（細節收進「看設定教學」）。


## [0.5.69] - 2026-07-01

### 變更
- **連線按鈕的 RDP/VNC/noVNC 圖示更好辨識**：三者原本共用「螢幕 + 10px 小字母」很難分辨；字母改為大（13.5px）且粗、佔滿螢幕，R / V / N 一眼可辨。分割按鈕的下拉箭頭收窄（連線清單頁 + IP 詳細資料頁）。


## [0.5.68] - 2026-07-01

### 新增
- **BMC 主控台的「符合視窗」按鈕**：序列主控台沒有視窗大小協商，全螢幕程式預設 80×24、四周留黑。此按鈕會把 `stty rows/cols`（用 xterm.js 的真實大小）指令送進 session，對齊瀏覽器視窗。滑過去立即彈出提示，說明它是**送指令**、需在 shell 提示字元按。被控端免裝任何腳本。
- **BMC 設定教學的疑難排解區**：SPCR 可能指錯 ttyS（用 echo 逐埠測）、baud 要對齊 SOL 的 Bit Rate、`TERM=xterm-256color` 讓 glances 這類 curses 工具不亂碼、以及符合視窗說明。README（中英）同步。


## [0.5.67] - 2026-07-01

### 修正
- **BMC「記住帳密」從未存檔**：憑證金庫的建立/列表端點不接受 `protocol='bmc'`（回 400、被 UI 吞掉），導致 BMC 密碼從未儲存、每次連線都重問。現已在建立/列表/權限分派都納入 `bmc`（僅密碼、`can_use_bmc`）。

### 新增
- **BMC 主控台內建序列主控台設定教學**。表單/工具列/空白畫面提示都有 **設定教學** 按鈕，點開逐步彈窗：找出 SOL 對應的 ttyS（ACPI SPCR/dmesg）、加 `console=tty0 console=ttySx,115200n8`（GRUB 或 PVE `/etc/kernel/cmdline`）、啟用 `serial-getty`、選用 BIOS Console Redirection、重新開機。README（中英）與 docs 首頁同步補上。


## [0.5.66] - 2026-07-01

### 變更
- **BMC 主控台空白畫面提示改為說明「兩層」序列主控台需求**：BIOS Console Redirection（POST/BIOS/開機選單）**加上** OS 序列主控台（核心 `console=ttySx,115200n8` + `serial-getty`；ttyS 由 ACPI SPCR 判定；PVE 走 `/etc/kernel/cmdline` + `proxmox-boot-tool refresh`）。沒設 OS 層，核心載入後 SOL 就空白。
- 測試：`test_map_provider` 接受預設 `builtin` 地圖來源。


## [0.5.65] - 2026-07-01

### 修正
- BMC 主控台終端機：加上明顯陰影，與 RDP/VNC 主控台畫面一致。
- **整合 DNS（Univention UCS）：儲存時帳號改為必填。** 空帳號會讓 UCS 回 `400「basic auth malformed」`，同步靜默抓 0 筆。


## [0.5.64] - 2026-07-01

### 修正
- **BMC 主控台連線按鈕現在會出現在 IP 詳細資料卡片上**（與 SSH/RDP/VNC 並列）。先前編輯視窗沒有渲染按鈕/發出事件。
- **BMC 主控台畫面改成與 SSH/RDP/VNC 一致**（卡片高度、左側標籤表單、「記住帳密」用 switch、標題 icon 對齊、狀態標籤工具列、滿版終端機）＋ 空白畫面時的「按 Enter」提示（SOL 閒置正常）。


## [0.5.63] - 2026-07-01

### 修正
- **連線管理頁 500**：BMC 讓 `list_connection_targets` 的 tuple 變 5 元素，但有一處仍以 4 元素解包，整頁報錯、0 筆。已修。
- BMC 主控台：IP 詳細資料頁補上連線按鈕（先前只有連線管理頁有）。

### 變更
- 用詞：BMC 主控台 UI 拿掉「帶外」（非台灣用語）；註解用 OOB。


## [0.5.62] - 2026-07-01

### 變更
- BMC 主控台：帳號輸入框改用通用範例（`ADMIN / root`）。


## [0.5.61] - 2026-07-01

### 新增
- **BMC OOB主控台（Beta）**：瀏覽器內 IPMI **SOL** 主控台（鍵盤 + 文字畫面），針對 BMC 管理 IP，併入「連線管理」
  與 IP 編輯（per-IP 開關）。走標準、跨廠的傳輸（`ipmitool` SOL over RMCP+），**cipher 自動回退（17→3）**、連線
  自我檢查（SOL 是否啟用 / 權限）、單一 session 處理、憑證金庫（`protocol=bmc`）、**權限與 SSH 同等級**、開/關
  皆稽核。非破壞：只有鍵盤 + 畫面，無滑鼠、無電源/感測/開機控制。Migration 0092（`bmc_enabled`）。安裝/升級
  自動裝 `ipmitool` + `freeipmi-tools`；nginx WebSocket 位置已涵蓋 `bmc`。（圖形截圖 adapter 屬未來、隔離的階段。）


## [0.5.60] - 2026-06-30

### 修正
- **子網路清單：CIDR 欄被擠壓。** `scroll-x` 設得遠小於各欄實際寬度總和，表格便把彈性的 CIDR/說明欄壓到 `minWidth`
  以下。把 `scroll-x` 改成實際總和並加大 CIDR 最小寬度，CIDR（重點欄）就能完整顯示：視窗太窄時表格改用水平捲動。


## [0.5.59] - 2026-06-30

### 變更
- 用詞：把殘留的「前綴」一律改成「首碼」（台灣慣用），主要是 OUI（MAC 製造商）搜尋框的提示文字。


## [0.5.58] - 2026-06-30

### 修正
- **IP 申請清單真正顯示子網路 CIDR。** 0.5.56 讓前端改用 `subnet_cidr`，但清單端點從未填這欄（只有詳細資料端點有填），
  所以還是退回顯示 UUID。清單回應現在會帶入 `subnet_cidr`。


## [0.5.57] - 2026-06-30

### 新增
- **IP 指示計圖例加上滑過 tooltip**，說明每個狀態（上線/近期出現/離線/保留/未知/閒置），並帶出實際的存活門檻。
  「近期出現」＝最近一次偵測落在「上線門檻（預設 30 分鐘）」到「其 4 倍（預設 2 小時）」之間：多半是剛漏掃或網路抖動。


## [0.5.56] - 2026-06-30

### 修正
- **IP 申請清單：「子網路」欄改顯示子網路 CIDR**，不再顯示子網路的原始 UUID（後端讀取本來就有回 `subnet_cidr`，
  只是清單沒用到）。

### 變更
- 新增 IP 申請對話框：標題與兩個按鈕（取消/送出）補上 icon。


## [0.5.55] - 2026-06-30

### 修正
- **IP 申請核准後，會把申請填的主機名稱與用途寫進配發的 IP。** 主機名稱以 **manual** 觀測記錄（最高優先序，之後
  掃描/同步不會蓋掉），用途寫進該 IP 的**備註**。（描述本來就有帶入。）直接核准與多關卡核准都適用（兩者走同一
  配發流程）。


## [0.5.54] - 2026-06-30

### 變更
- 變更密碼對話框：標題與下方兩個按鈕（取消/變更密碼）補上 icon，與其它對話框一致。


## [0.5.53] - 2026-06-30

### 變更
- **IP 清單：閘道/DHCP 伺服器標記改用緊湊 icon（附 tooltip）**，取代原本的寬文字標籤，不再把 IP 擠成一個字一行
  的直條。落在 DHCP 範圍內以小圓點呈現。
- **IP 清單：加寬 OS 欄位**（110→150 px），OS 類別標籤不再被截斷。


## [0.5.52] - 2026-06-30

### 變更
- **掃描代理 installer 改為先裝 base tools（`curl git sudo`），並預設安裝 `avahi-utils`（mDNS）**：mDNS 名稱解析
  開箱即用（原本要 `JT_IPAM_ENABLE_MDNS` 才裝）。`avahi-utils` 會帶起 `avahi-daemon`（UDP 5353）；`JT_IPAM_NO_MDNS=1`
  可不裝 mdns、`JT_IPAM_SKIP_PROBE_TOOLS=1` 略過所有探測工具。
- **文件：安裝說明改為先裝 `curl`**（最小化系統可能沒有，一行式安裝需要它）。


## [0.5.51] - 2026-06-30

### 變更
- **LibreNMS「自動加入裝置」改為預設開啟**（既有整合也由遷移一併打開），這樣每次同步/拉取就會順帶把裝置
  match-or-create 成 jt-ipam 裝置，不必每次再手動按「連結裝置」。

### 新增
- **整合 DNS：清單新增「立即同步」按鈕**。DNS 原本只由排程計時器靜默同步（不會出現在「作業」）；手動拉取現在會
  排入 `dns.sync` 作業，像其它整合一樣顯示在「作業」裡。


## [0.5.50] - 2026-06-30

### 變更
- **子網路掃描：啟用掃描時必須明確選擇掃描方式**，可選「本機直接掃（jt-ipam 主機）」或指定一個掃描代理；沒選就
  存檔會被擋下並提示。原本語意含糊的「留空＝主機直接掃」改成明確的**本機直接掃**選項，這樣在主機掃不到 LAN 的
  環境（如 Docker）就不會「掃了卻什麼都沒發生」。既有用本機掃的子網路會顯示為「本機直接掃」。


## [0.5.49] - 2026-06-30

### 新增
- **本機帳號自助變更密碼**：右上角帳號選單新增「變更密碼」，開啟對話框驗證目前密碼並設定新密碼（≥ 12 字）。
  外部認證帳號（LDAP/SSO）不顯示此入口。新端點 `POST /api/v1/auth/change-password`（有稽核）。


## [0.5.48] - 2026-06-30

### 修正
- **pfSense 同步不再因兩種狀況中斷**：(a) 別名的 `detail` 欄回傳為 **list**（現在會攤平成字串）、(b) NAT
  port-forward 的 **target 是別名名稱**而非 IP（現在會略過、不再硬轉 INET）。兩者先前都會丟 asyncpg `DataError`
  並中斷整個抓取。

### 變更
- **掃描代理 OS 偵測改用 `nmap --osscan-guess`**：沒有精確指紋匹配的主機也能得到推測 OS（取信心最高的那個、附
  信心百分比），不再完全空白。代理 v1.6.0（會自動更新）。


## [0.5.47] - 2026-06-30

### 修正
- **IP 關係圖：掛在機櫃上的裝置即使自身沒設地點，也會繼承機櫃所在地點（機房）。** 先前這類裝置（例如某 PVE
  節點的機櫃有設地點、但裝置本身的 `location_id` 是空的）關係鏈會停在機櫃，導致同一機櫃的兩台主機呈現不一致：
  一台有機房、一台沒有。


## [0.5.46] - 2026-06-29

### 新增
- **IP 清單：每筆 IP 的特殊角色標記**，包括**閘道**（所屬子網路閘道）、**DHCP 伺服器**（對應到已整合 OPNsense/
  pfSense 防火牆 IP 時自動標記，另在 IP 編輯視窗有手動開關）、以及**在 DHCP 範圍/租約內**。以 IP 旁的小色標
  ＋tooltip 呈現。


## [0.5.45] - 2026-06-29

### 變更
- **區段：隱藏「嚴格模式」開關（與欄位）。** 那是 phpIPAM 相容欄位、jt-ipam 從未強制，開關按了沒作用。欄位仍會
  儲存並透過 phpIPAM 相容 API/遷移原樣保留（既有值不動），只是不再以開關呈現。


## [0.5.44] - 2026-06-29

### 修正
- **AI 對話小工具在尚未啟用 LLM/AI 前不再出現**（管理 → LLM/AI）。新安裝時原本還沒設定 LLM 就能輸入並按送出；
  `/me` 現在會回 `ai_enabled`，小工具依此顯示/隱藏。
- **LLM/AI 設定：未開啟「啟用 Ollama 伺服器連接」時不再自動抓模型清單**，因此不會再冒出「無法連 Ollama：
  Internal Server Error」。關閉時會清掉清單與錯誤。
- **LLM/AI：模型名稱的「(未在 Ollama 找到)」前補一個半形空格。**


## [0.5.43] - 2026-06-29

### 新增
- **Docker Compose 內網/離線部署流程**：`offline-export.sh` 在有外網的主機 build 並把四個映像（app + postgres/redis）
  打包成一個壓縮檔；`offline-import.sh` 在沒有外網的主機載入並啟動（`--no-build --pull never`）。安裝與升級同一套流程。
  說明見 `deploy/docker/README*`。

### 變更
- 用詞：異常偵測「MAC 漂移」→「MAC 變動」（台灣慣用）。


## [0.5.42] - 2026-06-29

### 修正
- **IP 清單「交換器位置」欄位加寬**，完整顯示 `交換器@埠號`（例 `switch-003@eth1/0/24`），不再截成
  `switch-003@eth1/…`。


## [0.5.41] - 2026-06-29

### 修正
- **機房/地點地圖（內建底圖）改為放大到剛好框住所有標記**，不再固定用 ~24°×16° 的大視野，鄰近的地點不會再
  擠成看起來像同一點。仍保留很小的最小視野，只為避免單點/極近點過度放大（內建低解析底圖會糊）。


## [0.5.40] - 2026-06-29

### 變更
- **pfSense 整合表格欄位與 OPNsense 一致**（名稱/API URL/TLS/最後同步/最後錯誤/操作）；移除多出來的
  啟用/同步項目/別名數/規則欄位。

### 新增
- **左側功能區會自動展開目前頁面所屬的群組**（管理/進階/子網路群組），不論是導覽過去或直接進入，
  都能一眼看到所在位置。


## [0.5.39] - 2026-06-29

### 修正
- **OPNsense 防火牆欄位選擇不再列出不存在的欄位。** 原本選單會列出 狀態/DHCP/ARP/OpenVPN/Rules/NAT，但表格
  根本沒有這些欄位（全勾選卻永遠不出現）。選單現在與實際欄位一致：名稱、API URL、TLS、最後同步、最後錯誤、操作。


## [0.5.38] - 2026-06-29

### 變更
- **pfSense 整合頁對齊 OPNsense 頁**：新增 TLS 欄位、當有整合關閉 Verify TLS 時顯示「TLS 驗證已停用」警告橫幅、
  表單內相同的 TLS 警告，以及相同的操作鈕順序（編輯/測試/同步/刪除）。
- **PVE LXC（xterm）主控台提示移到工具列**（接在狀態標籤右邊、單行、太長以 … 截斷、可關閉），不再佔整行，
  文字也更精簡。


## [0.5.37] - 2026-06-29

### 新增
- **異動記錄超過指定天數的項目以淡色顯示**，讓近期變更更明顯。天數於 管理 → 系統設定 → 顯示 設定
  （預設 30 天；0 = 不淡化）。套用在 IP 詳細資料的異動時間軸與「IP 異動記錄」頁。


## [0.5.36] - 2026-06-29

### 新增
- **PVE LXC（xterm）主控台：可關閉的提示橫幅**，若畫面只有游標、沒有提示字元，提醒你在畫面中按一下 Enter
  （PVE LXC 主控台的已知特性）。


## [0.5.35] - 2026-06-28

### 修正
- **RDP：修飾鍵組合（Ctrl+V/Ctrl+C/Ctrl+A…）現在可用，剪貼簿貼上也才真的貼得出來。** 原本字母/數字鍵
  以 unicode 字元送出，而 RDP 的 unicode 鍵事件不會與 scancode 的 Ctrl/Alt 修飾鍵組合，所以 Ctrl+V 沒作用
  （只會打出「v」）。現在按住修飾鍵時，該鍵改用 scancode 送出。已對真實 Windows 主機端到端驗證（Ctrl+V 時
  被控端回 `CB_FORMAT_DATA_REQUEST`、我們回傳剪貼簿文字）。
- RDP「貼上」鈕現在會回報實際送進被控端剪貼簿的字數。


## [0.5.34] - 2026-06-28

### 修正
- **RDP 貼上：修正啟用後 RDP 連上約 10～20 秒就斷線。** 被控端在我們還沒設定任何剪貼簿文字時就來要資料，
  會讓 aardwolf 的 cliprdr 通道撞 `'NoneType' object has no attribute 'datatype'` 而整條斷線。改成連線時
  先放一個空字串到剪貼簿，`clipboard.data` 就不會是 null。

### 變更
- **所有主控台（SSH/RDP/VNC/noVNC/xterm）斷線時，被控端顯示區會反灰**（灰階＋變暗、停用互動），
  讓使用者一眼看出已中斷。


## [0.5.33] - 2026-06-28

### 修正
- **使用者管理表格：操作欄改為固定在右側**，視窗較窄、表格水平捲動時操作欄仍看得到（原本會被捲出畫面）。


## [0.5.32] - 2026-06-28

### 新增
- **RDP 主控台：選用的單向貼上（控制端 → 被控端）。** RDP 工具列新增「貼上」鈕，把本機剪貼簿的文字送進被控端
  剪貼簿（純文字，再於遠端按 Ctrl+V）。被控端的剪貼簿**不會**回傳到瀏覽器/伺服器。由管理者設定
  **管理 → 系統設定 → 資安 → 允許 RDP 控制端貼上文字到被控端**控制，**預設關閉（deny by default）**。
  後端只有在開啟時才掛 RDP 剪貼簿（cliprdr）通道，貼上長度有上限。已對真實 Windows RDP 主機端到端驗證。


## [0.5.31] - 2026-06-28

### 修正
- **連線管理頁的 PVE 主控台按鈕對齊 IP 詳細資料頁**：標籤只放 noVNC/xterm，右上角加一個「PVE」小標
  （取代原本內嵌的「·PVE」）。


## [0.5.30] - 2026-06-28

### 修正
- **PVE 主控台（noVNC/xterm）中斷連線行為比照 RDP**：按「中斷連線」（或連線掉線）後停在「已關閉」狀態、
  畫面凍結在最後一幀並出現「重新連線」鈕，不再直接退回連線表單。


## [0.5.29] - 2026-06-27

### 修正
- **noVNC/xterm 主控台畫面加上與 RDP 一致的外框**（邊框＋圓角＋陰影），不再是無框貼齊。


## [0.5.28] - 2026-06-27

### 修正
- **PVE 主控台連線表單對齊 SSH 表單。** 自動選最近一筆已存的 PVE 帳密（精簡表單、可直接連線），選了已存帳密時
  提示文字也跟著切換，卡片標題/連線鈕圖示依協定顯示（xterm → 終端機、noVNC → 螢幕）。


## [0.5.27] - 2026-06-27

### 修正
- **PVE xterm（CT）主控台的終端機四周留內距**（比照 SSH 主控台），不再貼齊邊緣。


## [0.5.26] - 2026-06-27

### 修正
- **版本資訊頁補上原本漏列的 noVNC 相依套件**：後端 `websockets`（PVE 主控台代理）與前端 `@novnc/novnc`。
- **連線管理頁的 PVE 主控台按鈕對齊 IP 詳細資料頁**：依類型顯示 xterm（CT）/noVNC（VM）、改用醒目色（橘/PVE），
  提示文字也改成「xterm 連線」/「noVNC 連線」，不再是籠統的「連線」。
- **全域搜尋：輸入符合的 Proxmox VMID 會直接列出該 VM/CT**（以名稱顯示、歸在「虛擬化」群組）。先前該結果用了
  下拉不認得的型別而被整個濾掉（只剩無關的 IP 比對）。


## [0.5.25] - 2026-06-27

### 修正
- **noVNC 按鈕改用獨立圖示**（螢幕內含「N」），不再沿用 RDP 圖示：noVNC 與 RDP 不再長得一模一樣。
- **PVE 主控台連線表單在錯誤狀態下也置中**（原本只有初始表單置中，連線失敗時卡片會卡在左上角）。
- **連線按鈕（SSH/RDP/VNC/noVNC）的提示改用系統內建即時彈窗**，不再用瀏覽器原生 `title`，連線管理頁與
  IP 詳細資料頁標頭都改。
- **修正用「已儲存的 PVE 憑證」連線時的 500**：儲存的密碼被重複解碼（`str` 沒有 `.decode()`）；改為比照
  RDP/VNC 只解一次。
- **稽核記錄**的 PVE 憑證目標改顯示其名稱（label），不再顯示原始 UUID。


## [0.5.24] - 2026-06-27

### 修正
- **裝置詳細資料頁：「編輯」改為就地開視窗**（原本會跳到裝置清單）。裝置編輯視窗抽成共用元件 `DeviceEditModal`。
- **虛擬化 VM 表格篩選：** 輸入數字（如 `102`）不再誤中 `memory_mb`（1024）等內部欄位，快速篩選現在只比對
  **顯示中的欄位**（名稱/VMID/節點/IP/MAC/狀態），且會比對 IP/MAC 清單裡的每一筆。


## [0.5.23] - 2026-06-27

### 修正/變更
- **PVE 主控台（noVNC/xterm）介面對齊 SSH/RDP/VNC。** 一樣的卡片連線表單（帳號 → 密碼 → 認證領域 順序、
  簡短「記住此帳密」），圖形 VM 主控台的工具列加上**送出按鍵 + 縮放（自動縮放/原始解析度）+「中斷連線」**。
  連線鈕用對的圖示/提示（noVNC vs xterm），連線類型篩選不再把「noVNC/xterm」截斷。
- PVE 主控台開關現在會出現在**一台 VM 的所有 IP** 上：多 IP 的 VM 改用網卡 MAC 解析，不再只認主 IP。
- **全域搜尋：** 純數字（如 `227`）現在也會當成可能的 Proxmox **VMID** 找出對應 VM/CT；右側提示顯示
  「VLAN / VMID」而非只有「vlan_number」。
- **機櫃：** 裝置視窗的「U 位 (起始)」欄位加寬（看得到數字），挑選 U 位也正確反映**半 U** 占用（左/右），
  可放進空的那半。


## [0.5.22] - 2026-06-27

### 新增
- **瀏覽器內 PVE 主控台（noVNC / xterm），針對 Proxmox VE 的 VM/CT。** 當某 IP 對應到 Proxmox 的 VM/CT，
  IP 編輯視窗會多一個開關，啟用後出現瀏覽器內主控台按鈕（右上掛 **PVE** 小標）：QEMU VM 開**圖形 noVNC**、
  LXC 容器開 **xterm 終端機**。連線用**你當下輸入的 PVE 帳密**（可選擇存進加密金庫，比照 SSH/RDP/VNC），並由
  PVE 自身權限把關：沒有 `VM.Console` 就連不上。瀏覽器只連 jt-ipam 的**同站** WebSocket，由後端位元組對接到
  PVE 的 `vncwebsocket`（VM 走 vncproxy、CT 走 termproxy）；帳密除選用金庫外不落伺服器、WebSocket 走單次票證、
  每場連線都稽核（`novnc.session_open` / `novnc.session_close`）。
- Proxmox 同步現在會回填每台 VM/CT 的主 IP（`VirtualMachine.primary_ip_id`），讓 IP 能解析到它的 PVE 主控台
  目標（既有 VM 也會補上）。


## [0.5.21] - 2026-06-27

### 修正
- 繁體中文用詞：地圖供應商相關文案與註解改用「內建/本機」，不用對岸用語「自帶/同源」。


## [0.5.20] - 2026-06-27

### 新增/變更
- **地圖供應商預設改為「內建（離線）」**：完全內建的世界地圖（不對外連線）。管理員仍可在
  設定 → 系統把地點頁預覽切成 **OpenStreetMap** 或 **Google Maps**。
- **OpenStreetMap 圖磚改走本機後端代理**（`/api/v1/system/map-tile/{z}/{x}/{y}`）：瀏覽器不直連 OSM，
  所以即使管理員選了 OSM，CSP 仍維持 `img-src 'self'` + COEP `require-corp`（ZAP 乾淨）。此代理為受限唯讀
  （URL 由伺服器端組、只連 OSM、圖磚座標驗證、小型記憶體 LRU 快取、nginx 限流）。
- Google Maps：頁內預覽用內建地圖（Google 圖磚依其條款不可代理）；「在外部開啟」連結才開 Google Maps。


## [0.5.19] - 2026-06-27

### 安全
- 針對唯一剩下的已接受發現（CSP `style-src 'unsafe-inline'`，Vue + Naive UI 先天造成，`v-show`/`:style`/
  浮動元件定位會產生 inline style *屬性*，CSP 無法用 nonce/hash 放行）做加固與文件化：開啟 Naive UI 的
  **`inline-theme-disabled`**，把主題樣式從 inline 屬性移進 `<style>` 區塊（縮小 inline 面積 + SSR/效能），並在
  `SECURITY.md`（中/英）記為**附補償控制的已接受風險**：嚴格 `script-src 'self'`（不能執行 JS）+
  `img-src`/`connect-src 'self'`（不能外洩）+ Vue 自動跳脫。實際已無可利用性。


## [0.5.18] - 2026-06-27

### 安全/變更
- **地點地圖改為完全內建、不再嵌入 OpenStreetMap。** 以內建的 Natural Earth 世界輪廓（public domain，本地投影）
  取代 OSM 圖磚。地圖現在在隔離/離線網路也能用、**完全不對 OSM 發請求**（不再洩漏管理員正在看哪些站點），也讓
  安全標頭可以收緊：CSP `img-src` 移除 OSM 例外、`Cross-Origin-Embedder-Policy` 升到最強的 **`require-corp`**
  （全站已零跨來源子資源）。nginx proxy snippet 也 `proxy_hide_header` COEP（單一來源）。
- **所有管理表格的欄位選擇標籤，現在會在即時切換語言時重新翻譯**：19 個 picker 改用 `computed`（原本會卡在
  進入頁面當下的語言）。
- pfSense NAT 同步已**用實機 port-forward 驗證**並修正欄位對應（NAT 埠用外部 `destination_port`、`target` 連到內部 IP）。

### 新增
- `deploy/zap-baseline.conf`：已記錄的 ZAP 基準三化（已接受、附理由的 low/informational 例外：Naive UI 的
  `style-src 'unsafe-inline'`、IPAM 範例 IP、靜態資產快取、SPA 偵測）。發版關卡＝ZAP 掃描**沒有此基準以外的發現**
  （0 FAIL/0 WARN）。


## [0.5.17] - 2026-06-27

### 變更
- **pfSense/OPNsense 一致性再加強。**「pfSense 防火牆」管理頁移除「檢視規則」按鈕：規則/別名檢視改在
  **進階 → 防火牆 (pfSense)**（唯讀），與 OPNsense 一致。選單更名：**防火牆 (OPN) → 防火牆 (OPNsense)**、
  **防火牆 (pf) → 防火牆 (pfSense)**，內頁標題同步一致；pfSense 規則頁籤改為「**防火牆規則**」。
- NAT 規則的**來源**篩選新增 **pfSense**，並把 pfSense NAT port forward 同步進 NAT 表
  （`source_origin = pfsense:<id>`），與 OPNsense NAT 並列顯示。

### 修正
- 欄位選擇選單的標籤現在會在**即時切換語言（免重整）時**立即重新翻譯：pfSense 各頁與 NAT 來源篩選原本會卡在
  進入頁面當下的語言。


## [0.5.16] - 2026-06-27

### 變更
- **pfSense 介面對齊 OPNsense 各頁。**「pfSense 防火牆」管理表格現在有欄位選擇 + 匯出與合適的預設欄位（操作欄在窄
  寬度下不再被切掉）；新增/編輯視窗間距修正（同步開關 / 提供 DSV 改成表單列分組）；頁面標題改為
  「**pfSense 防火牆**」（原「整合 pfSense」）。
- 進階的「防火牆規則 / 別名」（OPNsense）改名為 「**防火牆 (OPN)**」。

### 新增
- **進階 →「防火牆 (pf)」**：唯讀的 pfSense 規則與別名檢視（整合選擇 + 頁籤 + 快速篩選 + 欄位選擇 + 匯出），
  比照 OPNsense 的「防火牆 (OPN)」頁。
- `pfsense` 已納入**主機名稱/ARP 來源順序**，預設排在 `opnsense` 之下。


## [0.5.15] - 2026-06-27

### 安全/文件
- **把安全標頭列為部署的必要設定，並在 install/upgrade 輸出中明確提示。** 當你用自己的邊緣反向代理/負載平衡器
  擋在 jt-ipam 前面（Mode C），**那台代理必須自己設安全標頭**（它們不會自動跨多一跳存活），否則對外網站就會完全沒有
  CSP/HSTS。外部代理 snippet（`jt-ipam-external-proxy-snippet.conf`）現在也會 `proxy_hide_header` 上游的安全標頭
  （去重，比照 v0.5.14 的內部 snippet）；INSTALL（中/英）、README（中/英）、首頁都把這列為**必要**並附上「從對外
  網址驗證」步驟；`jt-ipam.sh install`/`upgrade` 也會印出必要標頭提示。


## [0.5.14] - 2026-06-27

### 安全
- **修正 `/api/*` 回應的安全標頭重複 + 過時 CSP**（由已登入 ZAP 掃描發現）。後端 middleware 仍送著 v0.5.8 之前
  的寬鬆 CSP（`frame-src` 還放行 google/openstreetmap），且在 nginx 之後每個 `/api` 代理回應都帶**兩份**安全標頭
  （HSTS/CSP/X-Frame-Options/Referrer-Policy/Permissions-Policy/COOP/CORP）：ZAP 報「Strict-Transport-Security
  multiple header entries」。已把後端 CSP 收成 `frame-src 'self'`（讓 `direct`/`self-signed` 模式也正確），並在 nginx
  代理 snippet 用 `proxy_hide_header` 把上游的安全標頭擋掉，讓 server 區塊的硬化值成為唯一來源。線上實測：每個標頭各
  一份、CSP 已收緊。


## [0.5.13] - 2026-06-27

### 修正
- **全測試套件與 lint 收綠。** 跑完整 pytest（412 項）+ 全新 DB 套 migration 0001→0088，修掉 4 個落後於先前
  功能異動的測試斷言：新 MCP 工具 `list_connection_targets`（漏進工具參數守門）、Proxmox guest-agent 的
  `timeout` 參數（測試 mock 簽章）、以及對外 MCP 開關關閉時改回 **403**（測試原本斷言 401）。另移除兩個
  無用變數 lint 錯誤、排序 import。不影響產品行為。


## [0.5.12] - 2026-06-27

### 新增
- **pfSense 整合 Phase 2**：防火牆**規則同步** + 唯讀的**規則 / NAT 檢視**（pfSense 頁的眼睛圖示），以及
  pfSense 的 **Graylog DSV** 端點：`…/lookup/pfsense/{id}/aliases`（別名 → 成員）與
  `…/lookup/pfsense/{id}/rules`（filterlog `tracker` → 規則說明），token 保護、每台可開 `expose_dsv`。新增每台
  開關：同步規則、提供 DSV。已對 pfSense CE 2.8.1 驗證。（migration 0088）
- TEST_CHECKLIST：新增 pfSense 整合測試段 + 近期功能抽測。


## [0.5.11] - 2026-06-27

### 新增
- **pfSense 整合（Phase 1）**：獨立的整合、有自己的設定頁（管理 → pfSense），與 OPNsense 完全分開。pfSense CE
  沒有內建 REST API，因此走第三方 **pfSense-pkg-RESTAPI** 套件（pfrest.org）：base path `/api/v2`、`X-API-Key`
  認證。會拉 **ARP 表**與 **DHCP 租約**，在限定的子網路範圍內 stamp IP 存活 / MAC / 主機名稱（重疊網段安全），
  並讀取**防火牆別名**。每台可分別開關同步（DHCP 預設關，避免與另一台 DHCP 衝突）、可限定子網路、Verify TLS、
  測試連線與立即同步；接進每 5 分鐘的定期同步。`pfsense` 已登錄為名稱/ARP 來源。已對 pfSense CE 2.8.1 端到端
  驗證通過。（migration 0087；防火牆規則/NAT/Graylog DSV 留待 Phase 2。）


## [0.5.10] - 2026-06-27

### 修正
- **子網路 IP 清單裡的「新增位址」沒有 IP 欄位可填**，按下新增會以 HTTP 422（缺 IP）失敗（issue #14）。新增表單
  現在會顯示必填的 **IP** 欄位（有帶入值時自動預填），IP 留空送出會在前端先擋下並提示。


## [0.5.9] - 2026-06-27

### 新增
- **通知矩陣**（管理 → 通知發送設定）：以「事件 × 管道（站內鈴鐺 / Email）」的矩陣勾選哪些事件要發通知。
  事件包含：IP 申請待審核 / 已核准 / 已拒絕、憑證即將到期或已過期、**代理成功更換新憑證**（新增）、憑證飄移、
  異常偵測有新發現。所有發通知的地方都改為依矩陣決定；憑證與異常事件現在也能寄 Email（原本只有站內）。
- **新事件 `cert.deployed`**：派送代理成功把某憑證換成新版時通知管理員（回報端點以「同一憑證/服務的舊指紋 vs
  新指紋」差異判定是否真的換新）。
- **憑證派送新增 `files`（僅換檔）服務**：只寫入憑證檔（fullchain + key 到 `/etc/ssl/jt-ipam`），**不做**設定
  測試、不 reload/restart 任何服務，給想自己處理重載的人用。


## [0.5.8] - 2026-06-26

### 安全
- **移除機房/地點頁內嵌的第三方地圖 iframe**（Google 地圖/OpenStreetMap），改成在新分頁開啟。原本內嵌會把
  第三方頁面（及其 JS）載進我方頁面：既是隱私外洩，也是 ZAP 報 **Cross-Domain JavaScript Source File
  Inclusion** 與 **Sub Resource Integrity Attribute Missing** 的來源（那些 script 是 Google/OSM 嵌入頁的，
  不是 jt-ipam 的）。現在只有使用者點了才會連到 Google/OSM。
- **收斂 CSP `frame-src` 為 `'self'`**（不再內嵌任何東西，拿掉 google/openstreetmap 允許來源）。
- **強化 nginx 參考設定**：隱藏上游（uvicorn）的 `Server` / `X-Powered-By` 標頭（不洩漏框架指紋），並加上
  `Cross-Origin-Resource-Policy: same-origin`。

### 文件
- INSTALL（中/英）與首頁現在都把**高安全性 nginx 反向代理列為正式環境標準**（TLS 1.2/1.3、HSTS preload、
  嚴格 CSP、完整安全標頭、隱藏上游版本指紋、後端只綁 loopback）。


## [0.5.7] - 2026-06-26

### 新增
- **MCP 用戶端設定產生器。** 管理 → LLM/AI 的「對外提供 MCP」卡片新增「產生用戶端設定」按鈕，直接產出可貼上的
  MCP 設定片段：Claude Desktop（走 `mcp-remote`）、opencode、mcpo、通用用戶端（Cursor/Cline/VS Code）；
  端點網址與 API 金鑰都已帶入，每段各有複製鈕。


## [0.5.6] - 2026-06-26

### 變更
- **異常偵測頁改成頁籤。** 四種偵測（IP 衝突/MAC 漂移/失聯 IP/未授權 IP）改用頁籤呈現，不再同一頁一直往下堆疊。
- **每個異常表格都可挑欄位**，內部用的 `ip_address_id`（UUID）欄位預設隱藏（仍可在「欄位」勾選）。

### 新增
- **MAC 漂移加上對應 IP/主機名稱**（從 IPAM 解析、ARP 補位）：一眼看出漂移的 MAC 是哪台主機。


## [0.5.5] - 2026-06-26

### 新增
- **掃描代理：新增「相依套件」欄。** 代理會回報它的探測工具盤點；欄位顯示裝好幾個（例如 `4/7`），點下去
  開詳細資料：每個工具裝了沒、版本多少、用於哪些探測（nmap → OS/連接埠、nmblookup → NetBIOS、avahi-resolve
  → mDNS…）、缺的附上安裝指令。可一眼看出「查不到機器名稱」是因為缺 `nmblookup`。代理自我更新到 v1.5.0
  才會回報（migration 0086）。


## [0.5.4] - 2026-06-24

### 修正
- **背景作業重啟後會永遠卡在「進行中」（issue #9）。** 作業是用 `asyncio.create_task` 跑在 worker 程序內，
  後端一重啟（部署 / 升級 / 當機）在跑的作業就消失了、但 DB 狀態還停在 running，於是「作業」頁永遠殘留
  「執行中」清不掉。啟動時改為把殘留的 pending/running 作業標成 `failed`（中斷：後端已重啟）。
- **LibreNMS 同步中途因裝置埠重複而中斷（issue #12）。** 埠同步改用 upsert（`ON CONFLICT (device_id, name)`）
  取代直接 INSERT，所以埠已存在時（例如多台 LibreNMS 裝置對映到同一台 jt-ipam 裝置、或同一介面被重複處理）
  不會再以 `device_port_unique_name` 的 `UniqueViolationError` 炸掉整批同步。


## [0.5.3] - 2026-06-24

### 修正
- **聯絡人群組無法新增 / 編輯 / 刪除：「Method Not Allowed」（issue #11）。** 後端原本只有
  `GET /contact-groups`，補上 `POST` / `PATCH` / `DELETE`。
- 補上 **Provider、電路、無線 SSID、無線連線** 原本缺少的 `DELETE` 端點：這些刪除鈕先前會回 405
  （同一類問題）。


## [0.5.2] - 2026-06-24

### 修正
- **Proxmox VM 清單只顯示 500 台（issue #9）。** 清單改為逐頁抓完整，所有 VM 都會顯示（例如 592 台而非
  500）；同一個「逐頁抓完」修正也涵蓋其他進階資源清單。
- **Proxmox 同步很慢 / 卡在「進行中」（issue #9）。** 每台 VM 的 guest-agent 取 IP 查詢（best-effort）
  改用 6 秒短逾時，避免執行中 VM 的 agent 無回應時，用共用的 20 秒逾時拖垮整批同步。
- **Wazuh agent 只顯示 200 台（issue #10）。** Agent 其實都有同步入庫；管理頁改為逐頁抓完，不再只抓前 200。
- **一併檢查其他整合是否有相同上限。** LibreNMS `/devices`、AdGuard 本來就會回全部；OPNsense 別名 /
  規則 / IPsec 搜尋不再卡在 1000 / 500（`rowCount = -1` ＝ 全部）。

### 變更
- 所有表格的分頁列最左側顯示總筆數（例如「共 592 筆」）。
- 右下角 AI 對話浮動按鈕平常半透明、移過去才變實心顏色。


## [0.5.1] - 2026-06-24

### 新增
- **RDP / VNC「送出按鍵」。** 連線中可送出被瀏覽器或作業系統攔截的特殊組合鍵（Esc、Tab、F1～F12、
  Ctrl + Alt + Del、⊞ Win、Alt + Tab；VNC 另含 macOS ⌘ 組合），選單以鍵帽樣式呈現並依平台帶 icon。
- **RDP「重新調整大小」。** 連線中按一下即以目前視窗大小重新連線、取得原生清晰畫面（aardwolf 無法
  連線中熱改解析度，故改以重連取得相符解析度）。
- **版本資訊頁強化。** 新增 asyncssh / aardwolf / Pillow 等套件版本、本機環境（作業系統 / 核心 /
  nginx / Node.js / PostgreSQL）與前端框架（Vue / Naive UI / Vite…）版本，並重整版面分區。
- **對外提供 MCP（唯讀）。** 管理 → LLM / AI 新增開關，打開後其它系統才能以 HTTP 呼叫本站 MCP
  （`/api/mcp`，Streamable HTTP / JSON-RPC）；可產生 / 重新產生**唯讀** API 金鑰（加密儲存），頁面以
  「名稱 → 值」顯示連線網址與認證標頭。唯讀金鑰一律擋下 6 個會異動資料的工具、工具清單也隱藏它們。
  預設關閉（deny by default）；既有 per-user API 權杖認證仍可用，且同受此開關控管。
- 新增 MCP 工具 `list_connection_targets`（唯讀）：列出已啟用瀏覽器遠端連線（SSH / RDP / VNC）且呼叫者
  可連線的 IP / 裝置，絕不回帳密。

### 變更
- 連線主控工具列：主機名稱右側加協定標籤（SSH / RDP / VNC）；按鈕改精簡且更明顯可按、中斷連線改紅色外框。
  進階→連線管理 與 IP 詳細資料的連線按鈕，只在欄寬不足時才收成 icon（門檻隨該列連線種類數放大）。
- 主機為 Proxmox VM 客體時，關係圖會畫出它所在的 PVE 節點（及該節點的機櫃/機房）：IP 與裝置詳細資料頁皆是。

### 修正
- **Proxmox 同一叢集內同名 VM 無法匯入（issue #8）。** VM 唯一鍵由 `(叢集， 名稱)` 改為 `(叢集， VMID)`
  （migration 0085）：Proxmox 允許同名不同 VMID 的 VM，原本會撞 `vm_cluster_name_uq` 而匯入失敗。
- **AI 對話：還原被當成文字吐出的工具呼叫。** 支援工具呼叫的模型偶發把呼叫寫成文字（而非結構化
  `tool_calls`）→ 改為解析並執行（不再把那段亂碼當答案顯示）；無法還原時顯示中性的重試提示。
- 對外 MCP 子應用不再提供 FastAPI 自動產生的 `/openapi.json`、`/docs`（MCP 以 JSON-RPC `tools/list`
  探索工具，非 OpenAPI；該 schema 對 MCP client 無意義且未經認證）。
- 稽核明細的 `switch_port` 顯示為 `device@port`（與其他頁一致）；憑證目標解析為 label 而非原始 UUID。


## [0.5.0] - 2026-06-22

### 新增
- **瀏覽器內 RDP 連線管理（Beta）。** 直接從 IP 詳細資料頁開 Windows RDP 桌面：已對「強制 NLA 的
  Windows 11」實機驗證。
  - 每 IP `rdp_enabled` 開關（migration 0083）；權限 `can_use_rdp`（deny-by-default，沿用 `can_ssh`
    能力）；詳細資料頁分割按鈕 + 進階→連線管理 的「RDP」篩選/操作。
  - 後端 `endpoints/rdp_console.py`：單次 ticket → WebSocket 橋接遠端桌面（NLA / CredSSP+NTLM）；
    畫面以 PNG tile 串流到 `<canvas>`，鍵盤/滑鼠/滾輪回送；目標 host 鎖死為編目 IP（防 SSRF）；
    連線開/關稽核（絕不記密碼）；並發上限 `rdp_max_sessions`。
  - 原生 `<canvas>` 繪製，**前端零新增相依**。解析度選單含「自動縮放」。
- **瀏覽器內 VNC 連線管理（Beta）。** 同一套模式套用於 VNC（RFB）目標：已對真實 VNC 伺服器驗證。
  - 每 IP `vnc_enabled` 開關（migration 0084）；權限 `can_use_vnc`；詳細資料頁分割按鈕 + 連線管理「VNC」。
  - 桌面尺寸由伺服器決定；畫面提供 **自動縮放 / 原始解析度** 切換（縮放時滑鼠座標正確換算）。
  - **VNC 認證僅支援 RFB security type None 與 VncAuth（密碼）。** 帳號型（UltraVNC MS-Logon、
    VeNCrypt、RealVNC RA2/RA2ne）不支援；連線畫面已標示。
- **選用相依、對基礎安裝零影響。** RDP/VNC 使用 `aardwolf`（pin 到有預編譯 manylinux wheel 的版本
  → 免 Rust 工具鏈）。install/upgrade 以 **best-effort** 安裝（`pip install --only-binary=:all: -e
  ".[rdp]"`）；無 wheel 即快速失敗、功能自動停用。後端偵測可用性，未安裝時前端隱藏入口。
- 共用的**個人加密憑證金庫**現可保管 SSH / RDP / VNC 帳密（`protocol` + 選填 `domain`）；憑證稽核
  記錄帶協定（如 `rdp_credential`）。

### 變更
- 進階→連線管理 一併列出 SSH/RDP/VNC 目標；OS 欄改用與詳細資料頁相同的來源優先序解析。
- nginx WebSocket upgrade location 拓寬涵蓋 SSH/RDP/VNC 主控路徑；升級會就地修補既有站台設定。

### 修正
- 稽核明細的 `switch_port` 顯示為 `device@port`（與其他頁一致）；憑證目標解析為 label 而非原始 UUID。

## [0.4.210] - 2026-06-21

### 新增
- **SSH 連線帳密「記住」功能（by-user 個別保管）。** 每位使用者可儲存自己的密碼/私鑰，
  下次直接選用，不必重打：
  - 後端 `ssh_credentials`（migration 0082）：密碼/私鑰/passphrase 各自**信封加密**
    （per-field 隨機 DEK，DEK 由主 KEK（ENCRYPTION_KEY）包覆，AAD 綁 owner+欄位）；明文絕不落 DB/log/回前端。
  - `GET/POST/DELETE /api/v1/ssh-credentials`：一律 owner-only、僅回遮罩（不含明文）。
  - 連線改以 **reference（credential_id）**：前端只送 id，後端在連線當下記憶體解密、用完即丟；
    仍須通過 `can_use_ssh(target)` 授權，scope 支援「綁定目標」與「個人預設（任一可連 IP）」。
  - 稽核：連線記錄 `credential_id`（永不記明文），接現有 SIEM 轉送；停用使用者即無法使用其帳密。
  - 前端連線表單加「已存帳密」下拉（選用即連）＋「記住此帳密」開關。

### 範圍外（roadmap）
- PTY session 錄製、敏感目標 MFA 二次驗證、外部 Vault/KMS 收 KEK、SSH CA 短效憑證。

## [0.4.209] - 2026-06-21

### 新增
- **進階 → 連線管理頁**：表格列出所有已啟用 SSH 且本人可連線的目標（後端 `GET /addresses/ssh/targets`，與 `can_use_ssh` 同樣 deny-by-default 過濾），支援排序 / 即時篩選 / 選欄位 / 匯出，每列可「SSH 連線」（新分頁）或下拉「另開視窗」。

### 變更
- IP 詳細資料頁的「SSH 連線」改為**點主鍵開新分頁**、**下拉開新視窗**（移除頁內嵌入式終端機）。
- SSH 連線表單欄位順序調整：認證方式移到最上、密碼緊接帳號下方。
- 連線狀態改成有色圓點藥丸徽章（已連線綠色脈動）、中斷 / 重新連線 / 另開視窗都加上圖示。

### 修正
- 啟用「SSH 連線管理」存檔後，SSH 按鈕需重新整理才出現：PATCH `/addresses/{id}` 回應未計算 `ssh_available`，已比照 GET 補上。

## [0.4.208] - 2026-06-21

### 新增
- **IP 位址 SSH 連線管理（嵌入式 / 另開視窗終端機）。** 在 IP 編輯視窗可開關「啟用 SSH 連線管理」；
  啟用後，具權限者會在詳細資料頁右上（編輯鈕左側）看到「SSH 連線」分割按鈕：主鍵在本頁開啟 xterm.js 終端機，
  右側下箭頭可選「另開視窗」開獨立全頁終端機。
- **連線安全：** 先以 JWT 換取 60 秒單次 ticket，再以 `?ticket=` 開 WebSocket（後端 asyncssh 橋接）。
  帳密/私鑰**只在連線時送出、不落地儲存、不記錄**；目標主機固定為該 IP 記錄的位址（防被當成通用 SSH proxy）；
  主機金鑰採 TOFU 信任後釘選（日後不符即警告）；連線開/關都寫稽核。
- **權限：** 新增獨立的「連線管理權限」(`users.can_ssh`)。admin、對該 IP 有寫入權者、或具連線管理權限且
  至少可檢視該 IP 者，方可使用（deny-by-default）。使用者管理頁可逐人開關。

### 變更
- nginx 站台設定（含外部反向代理範本）新增 WebSocket upgrade 標頭與 SSH 終端機長連線逾時（`deploy/nginx/*.conf`）。
  ⚠️ prod 實機 nginx 需同步套用此設定。
- 前端新增相依 `@xterm/xterm` / `@xterm/addon-fit`（純前端、build 時打包，安裝/升級的 pnpm 安裝會自動帶入）。

## [0.4.207] - 2026-06-19

### 變更
- **Docker Compose 的管理員密碼自動產生。** `gen-env.sh` 現在會連 `admin` 密碼一起隨機產（印在輸出、存進
  `.env` 的 `JT_IPAM_ADMIN_PASSWORD`，0600），backend 首次啟動就用它建好 admin，可直接登入（比照 systemd 安裝的「自動建 admin」體驗）。
- **首頁部署區改成兩區塊：**「主力：systemd + apt」與「選用：Docker Compose」，各自有框 / 標籤 / 淡底，
  並各自列出安裝 / 首次密碼 / 升級指令。Docker 區明確標出升版是 `./update.sh`（**別用 `jt-ipam.sh upgrade`**）。
- docs/INSTALL §2.7 與 deploy/docker README（中英）的「第一個管理員」同步更新成上述自動產密碼行為。

## [0.4.206] - 2026-06-19

### 變更
- **Graylog DSV 設定頁的「格式」與「權杖」改成左右兩張卡片**（各自有框 / 淡底 / 圓角），視覺上明顯分開、
  窄螢幕自動換行，取代原本上下堆疊的排版。

## [0.4.205] - 2026-06-19

### 修正
- **Docker Compose 部署兩個啟動問題**（用 docker compose 完整實跑後抓到）：
  1. **`.env.example` 的 `BACKEND_BIND_HOST=0.0.0.0` 會被安全檢核擋下**（nginx 模式要求綁 loopback）→ 改成
     `127.0.0.1`；容器內 uvicorn 仍以 `0.0.0.0` 綁（由映像 CMD 控制、只在 compose 網路內、不對主機開埠）。
  2. **`sync` / `web` 在資料庫遷移完成前就啟動**（`depends_on: service_started` 只等容器起來）→ `backend`
     加 healthcheck（uvicorn 開始監聽＝遷移已跑完才算 healthy），`sync` / `web` 改 `depends_on: service_healthy`，
     不再出現首次啟動 `relation "opnsense_firewalls" does not exist`。
- 已用 `docker compose up` 完整實跑驗證：5 個服務健康、HTTP→HTTPS 轉址、前端與 `/api` 反代皆 200、admin 自動建立、
  管理員登入回 access_token、`sync` 迴圈 0 錯誤。

## [0.4.204] - 2026-06-19

### 新增
- **選用的 Docker Compose 部署**（`deploy/docker/`）。次要 / 選用方式（主力仍是 systemd + apt）：
  一組 compose 起 `postgres`(pgvector) / `redis` / `backend` / `sync`（背景同步迴圈取代 systemd timer）/
  `web`(nginx，服務前端 + 反代 `/api` + 自簽 HTTPS)。附 `gen-env.sh`（產生隨機密鑰）與 `update.sh`
  （`git pull` → 重建 → 重啟）。**升版只要 `./update.sh`**：backend 容器啟動時自動跑 `alembic upgrade head`，
  不需手動遷移。已實測：映像可建置、fresh pgvector 跑完 0001→0080 全部遷移、自動建管理員、uvicorn 正常啟動。

## [0.4.203] - 2026-06-18

### 變更
- **Proxmox VE VM DSV 改為每叢集一個（支援多個 PVE 叢集 / 獨立節點）。** 因為 vmid 在不同叢集間會重複，
  全域單一 DSV 會混淆。新增每叢集端點 `GET /api/v1/lookup/proxmox/{cluster_id}/vms`；Graylog DSV 設定頁
  的來源表格會**每個叢集各列一筆**（比照 OPNsense 多防火牆），各自獨立網址 / Lookup Table。
  全域 `…/proxmox/vms`（所有叢集、去重）仍保留，單叢集環境可直接用。

## [0.4.202] - 2026-06-18

### 新增
- **Graylog DSV 新增 Proxmox VE VM 來源（vmid → VM 名稱）。** 端點 `GET /api/v1/lookup/proxmox/vms`
  （沿用 Graylog DSV token），key = Proxmox VMID、value = 已同步的 VM 名稱，讓 Graylog 把記錄裡的
  vmid 補上可讀的 VM 名稱。跨叢集 vmid 若重複，每個 vmid 只輸出第一筆。Graylog DSV 設定頁的來源表格
  自動帶出這筆（全域、與「IP → 主機名稱」並列）。

### 修正
- **防火牆 DSV 提示文字的欄位索引也修正**為 key 欄=0、value 欄=1（0 起算；前一版只改了主教學表格、漏了這段提示）。

## [0.4.201] - 2026-06-18

### 變更
- **子網路詳細資料頁工具列加「刪除」按鈕**（帶確認框）。原本只能回「全部子網路」清單頁、用操作欄垃圾桶或批次刪除，
  而操作欄常被擠到表格最右邊不好按；現在打開某個子網路就能直接刪，刪除後刷新側邊子網路樹並回到清單頁。

## [0.4.200] - 2026-06-18

### 修正
- **版本檢查把舊版誤判成新版。** 「檢查 GitHub 最新版」原本用字串比較（`!=`），會把 `0.4.79` 當成新過
  `0.4.199`（字串 `'7' > '1'`）；且發佈是 push 到 main、不一定建 release/tag，原本退回讀到舊 tag。
  改成**主要讀 main 分支的 `version.py`**（反映真正已發佈的版本），比較一律用**數字序**，tags 退路也取數字序最大者。

### 變更
- **版本資訊頁版面：**「檢查 GitHub 最新版」移到上排第三格（與「現行版本 / Python」同一排），不再獨佔整列。
- **LibreNMS 自動建立 IP 的子網路選擇加固，避免建錯單位。** 落點子網路改為「唯一且最精確（最長首碼）」者：
  多層巢狀取最精確；**重疊網段、多個相同最長首碼都包含時 → 不猜、直接略過**（寧可不建也不要建到別的單位）；
  沒有任何既有子網路包含則不建。要消除歧義就在該 LibreNMS 整合設「限定子網路範圍」。

## [0.4.199] - 2026-06-18

### 修正
- **Graylog DSV 教學的 Key/Value column 索引寫錯。** Graylog「DSV File from HTTP」配接器的欄位索引是
  **從 0 起算**，正確值是 **Key column = 0、Value column = 1**；教學頁與 README 原本誤寫成 1/2。

## [0.4.198] - 2026-06-18

### 修正
- **防火牆規則 DSV（`rid → alias`）漏抓 UUID 格式的規則。** filterlog 的 `rid`（pf 規則 label）有兩種格式：
  32 碼 md5（純 hex）與 UUID（含「-」）。原 `_RL_LABEL` 正規式 `[0-9A-Za-z]+` 不含「-」，導致 UUID label
  的規則整條比對失敗、被漏掉，只剩 md5 那幾條（某台防火牆實測只抓到 10 條、應為 59 條 / 涵蓋 44 個別名）。
  改成抓引號內全部內容（label 內容即 `rid`），md5/UUID/自訂 label 都涵蓋。
  ＞ 註：`rid → alias` 本質上只會涵蓋「被有 label 的規則引用到」的別名；沒有被任何規則用到的別名不會有 `rid`
  （也不會出現在 filterlog），屬正常。

## [0.4.197] - 2026-06-18

### 新增
- **憑證派送代理可對應到裝置。** 編輯派送代理時可選擇「對應裝置」（`cert_agents.device_id`，migration 0080，
  裝置刪除→SET NULL）。對應後：①「派送代理」清單與「進階 → 憑證派送現況」頁的**代理名稱可點**，直接進入該裝置詳細資料；
  ②**來源 IP 欄可點**，後端把代理回報的來源 IP 解析到 IPAM 對應的位址（重疊網段時優先取掛在該對應裝置上的同 IP），
  前端連到該位址詳細資料。未對應裝置或來源 IP 在 IPAM 查無對應時，維持純文字。

### 變更
- **Graylog DSV 串接教學調整：**「格式」（輸出設定）與「重新產生權杖」（金鑰）是兩回事，不再並排同列。
  Extractor 與 Pipeline 是**擇一**的兩種做法（不是先後步驟），改成步驟 2 底下的「做法 A/做法 B」、
  共用同一個「要查的 log 欄位」輸入，不再各編號為步驟 2、3。點值複製的提示改為「已複製到剪貼簿」。

## [0.4.196] - 2026-06-18

### 新增
- **LibreNMS 同步可自動建立探索到的 IP。** 每個 LibreNMS 整合新增「自動建立探索到的 IP」開關
  （預設開啟）：同步裝置時，會把受監控裝置的**主 IP**自動建進對應的既有子網路
  （標 `discovery_source=librenms`）。只建裝置主 IP、不含 ARP 鄰居；若該整合設了限定子網路範圍，
  只在範圍內建立；子網路若尚未在 IPAM 建立則略過。解決「只接 LibreNMS、未佈掃描代理」時，子網路內
  0 個 IP、即時狀態與使用率全 0 的困惑（LibreNMS 進來的是裝置，原本只 stamp 既有 IP、不建立）。

### 修正
- **儀表板「即時狀態」把掃描代理/LibreNMS 判定的上線誤算成「未知」。** 計數時比對的是大小寫不符的
  固定字串（`Online (scanner)` 等），但實際寫入值是小寫帶來源後綴（`online (scanner)`/
  `online (librenms)`）→ 改用 `startswith("online")` 比對（比照 `recompute_effective_status`）。

### 變更
- **預設對話模型改為 `gemma4:26b`**（原 `gpt-oss:120b`）：與 README 既有建議一致；未在 LLM 設定頁
  覆寫的環境（含全新安裝）即以此為預設。已覆寫者不受影響。
- **文件：** 本地 AI 加值區塊加註「本套件無內建 LLM Server，請在有 GPU 算力的主機安裝好 LLM Server
  後再提供給 jt-ipam 接取使用」。

## [0.4.195] - 2026-06-18

### 變更
- **Graylog DSV 頁面收尾。** DSV 來源表格的操作欄移除多餘的「複製」鈕（值的複製已在下方教學提供，點即複製）；
  「詳細資料」鈕更名為「網址 / 設定」，更貼切其顯示的查表網址與設定內容。
- **「要查的 log 欄位」輸入框移進步驟 2（Extractor）。** 原本孤立在步驟 1 與步驟 2 之間、沒有步驟編號；
  現在放在它第一個被用到的地方（Extractor 的 Source field 上方），步驟 3（Pipeline）的說明也改成指向「步驟 2 設定的 log 欄位」。

## [0.4.194] - 2026-06-18

### 變更
- **Graylog DSV 串接教學再優化。** 步驟改用明顯的數字圓圈（比照憑證安裝說明），每個來源（包含防火牆規則/
  別名 DSV）都同時提供 **Extractor 與 Pipeline 兩種**做法（各自帶該來源的實際欄位/Lookup Table/輸出欄位）。
  設定表格左欄（欄位名）加上淡底與值區分；每個要貼進 Graylog 的值都**點一下即複製**（點任何灰底的值）。

## [0.4.193] - 2026-06-18

### 變更
- **Graylog DSV 頁面：端點清單改成真正的資料表格，並驅動下方教學。** DSV 來源表格加上排序、欄位選擇、
  篩選框與重新整理；點某一列即選取該來源，下方 Graylog 串接教學會重繪成那個來源的版本（正確的查表網址、
  Lookup Table 名稱、key/value 欄位與對應的 pipeline rule：IP→主機名稱保留 LAN cidr_match 判斷、防火牆
  規則/別名則用單純的 rid/alias 查表），切換時帶淡入淡出過場。頁面也移除固定寬度限制、改用全寬。
  用詞：「詳細資料」→「詳細資料」。

## [0.4.192] - 2026-06-18

### 變更
- **Graylog DSV 頁面改成一張可擴充的端點表格 ＋ 詳細資料抽屜。** 原本每個 DSV 來源各攤一張卡片、兩個網址框，
  防火牆一多就很亂；現在所有 DSV 端點（IP→主機名稱、每台防火牆的規則與別名查表）統一列在一張表
  （名稱/對照/狀態/操作），點「詳細資料」開抽屜顯示 HTTPS ＋ 內網 HTTP 網址、複製鈕與該來源設定
  （IP→主機名稱的開關/路徑放在抽屜內）。共用的格式與權杖放在表格上方。日後新增 DSV 類型只要多一列，版面自動容納。

## [0.4.191] - 2026-06-18

### 新增
- **OPNsense 防火牆 Graylog DSV（規則 label→alias、alias→成員）。** 除了既有的 IP→主機名稱 DSV，每台
  OPNsense 防火牆可再對外提供兩支 token 保護的查表給 Graylog 補實防火牆 log：
  `/api/v1/lookup/firewall/{id}/rule-aliases`（key=filterlog `rid`/pf 規則 label，value=該規則引用的
  alias 名）與 `/api/v1/lookup/firewall/{id}/aliases`（key=alias 名，value=成員清單）。規則對照每輪同步從
  `/api/diagnostics/firewall/pf_statistics/rules` 解析（涵蓋使用者/外掛/自動規則）；別名 DSV 用已同步的
  alias 內容。每台防火牆用新的「提供防火牆 DSV」開關啟用（整合 → OPNsense），各自的查表網址（不同 path）
  顯示在 Graylog DSV 設定頁。Migration 0078（opnsense_rule_labels ＋ opnsense_firewalls.expose_dsv）。

## [0.4.190] - 2026-06-17

### 變更
- **電路表格新增「速率 / 固定 IP / 閘道」欄位。** 這些欄位電路本來就有（編輯表單也有），只是清單沒顯示；
  補上易讀的速率欄（↓下載 / ↑上傳，自動換算 Gbps/Mbps/kbps）以及固定 IP/CIDR、閘道欄（都可在欄位選擇器開關）。

## [0.4.189] - 2026-06-17

### 安全性
- **清掉 Dependabot 開啟中的警示**（前端建置工具鏈），用 `pnpm.overrides` 釘到修補版：`form-data` ≥4.0.6
  （CRLF 注入，GHSA-hmw2-7cc7-3qxx，經 axios/jsdom 引入）、`vite` ≥6.4.3（Windows `server.fs.deny` 繞過，
  GHSA-fx2h-pf6j-xcff，同時修掉內含的 launch-editor NTLMv2 警示）、`js-yaml` ≥4.2.0（merge key 二次方
  複雜度 DoS）。`pnpm audit` 已乾淨、建置不變（vite 仍在 6.x）。這些都是建置/開發相依，不在前端正式 bundle 內。

## [0.4.188] - 2026-06-17

### 變更
- **掃描代理 installer 預設不再安裝 avahi（mDNS）。** `avahi-utils` 相依 `avahi-daemon`，裝了會起一個常駐
  服務、監聽 UDP 5353 並對外廣播主機 mDNS：對多數伺服器是不必要的副作用。installer 現在預設只裝 `nmap`
  （OS）與 `samba-common-bin`（NetBIOS），兩者都不起 daemon；mDNS 改用 `JT_IPAM_ENABLE_MDNS=1` 才裝。
  （主伺服器安裝/升級從來不碰這些。）安裝說明也標明 avahi-utils 會一併啟動 avahi-daemon。

## [0.4.187] - 2026-06-17

### 變更
- **NetBIOS / mDNS 主機名稱來源在 IP 詳細資料顯示在地化標籤**（來源標籤與「釘選主機名稱來源」下拉），與來源優先序頁
  一致。新增回歸測試：驗證掃描代理回報的 NetBIOS / mDNS 名稱會各自記成獨立的 `netbios` / `mdns` 觀測來源。

## [0.4.186] - 2026-06-17

### 修正
- **IP 位址編輯視窗的「儲存」按鈕沒反應/改動遺失（issue #6，感謝 @lin-junyou）。** 條件渲染的操作按鈕
  （儲存/編輯/新增/取消/返回）與刪除確認框以 `v-if`/`v-else` 共用同一位置、且沒有唯一 `:key`，導致 Vue 在
  檢視↔編輯切換時重用 vnode、保留了**上一個分支的** `@click`：按「儲存」實際觸發的是返回/編輯，改動就被默默
  丟掉。已為每個條件按鈕/確認框補上穩定 `key`（行內 `#header-extra` 與視窗 `#footer` 都修）。
- **Ubuntu 26 安裝失敗「requires a different Python: 3.14 not in '<3.14,>=3.11'」（issue #5，感謝 @Ghucos）。**
  Ubuntu 26.04 預設 Python 3.14，但後端 `requires-python` 把上限卡在 3.14 以下，pip 直接拒裝。放寬為
  `>=3.11,<3.15` 以允許 3.14。

## [0.4.185] - 2026-06-16

### 新增
- **掃描代理的 NetBIOS 與 mDNS 名稱探測真正實作了**（先前這兩個探測可勾選、但其實是 Phase B 空殼、不會產生
  任何名稱）。代理現在會對「有勾選且存活」的主機實際執行 `nmblookup -A <ip>`（或 `nbtscan`）查 NetBIOS 名、
  `avahi-resolve -a <ip>` 查 mDNS（.local）名，並回報結果。兩者各自記為**獨立的主機名稱來源**（`netbios` /
  `mdns`），可在 **名稱 / ARP 來源順序** 頁分別排序或停用。代理升到 v1.4.0（會自我更新）。SNMP 仍刻意不實作
  （需社群字串/憑證）。無 migration（觀測表 source 欄無 CHECK 限制）。

## [0.4.184] - 2026-06-16

### 變更
- **登入頁語言切換改為點開下拉再選**（列出兩種語言），不再是一按就切。
- **來源順序頁的「儲存順序」按鈕加上儲存 icon**（五個區塊都加）。

## [0.4.183] - 2026-06-16

### 變更
- **登入頁加上語言切換**（繁體中文 ⇄ English）於卡片標題列，登入前就能切換語言。
- **通知鈴鐺整理：**「通知」標題前與「全部標為已讀」按鈕都加了 icon；通知很多時改為在彈窗內捲動（限制高度），
  不再往下長過畫面。
- **IP 申請通知改為中文**（「IP 申請已核准」/「IP 申請已拒絕」），取代原本寫死的英文「IP request approved/rejected」
  （與其他站內通知一致）。
- **掃描代理表格欄寬：** 來源 IP 欄不再換行，多餘寬度由名稱與最後錯誤兩欄分攤，名稱欄不再過寬留白。

## [0.4.182] - 2026-06-16

### 變更
- **登入：SSO 按鈕只在該供應商已設定時才顯示。** `/auth/realms` 會一併回報 OIDC / SAML 是否啟用，登入頁
  只在該供應商真的設定好時才顯示對應按鈕：點「用 SAML 單一登入」不會再跳出原始的
  `{"detail":"SAML is disabled"}` 錯誤頁；兩者都沒啟用時整個「或使用 SSO」區塊隱藏。
- **登入：標題前方加上 jt-ipam logo。**
- **Webhook：事件改成附說明的勾選清單**，不再是自由輸入標籤。清單就是後端實際會發送的事件
  （`subnet.created`、`ip_request.created`/`.fulfilled`/`.rejected`、`anomaly.detected`）加上 `*`（全部），
  每項都有一行說明。
- **整合限定子網路範圍：版面更整齊。** 六個整合設定頁的子網路下拉與重疊警告改為整列堆疊，不再左右擠在一起。
- **RIPE/TWNIC 匯入：欄位不再太擠**，Handle/CIDR/目標 section 各列之間加了適當間距，提示文字不再緊貼下一個標籤。

### 新增
- **LLM 設定：可選的「對話上下文長度」(`num_ctx`)。** 讓管理員調高對話模型的上下文視窗，避免工具多、注入資料量
  大的 MCP 對話超過 Ollama 預設（約 4096）而被默默截斷。留空/0＝沿用模型/Ollama 預設；只帶進對話的 Ollama
  `options.num_ctx`（不影響嵌入模型）。

## [0.4.181] - 2026-06-16

### 變更
- **憑證詳細資訊排版更整齊。** 憑證「檔案」視窗裡各版本的詳細資訊（網域/主體/簽發者/序號/有效期/
  指紋/上傳時間）改成兩欄對齊的格線（定義清單），所有值對齊到同一欄，序號與指紋改用等寬字型。原本是
  參差不齊的「標籤：值」逐行清單。

## [0.4.180] - 2026-06-16

### 修正
- **Debian 13 上 nginx 設定測試失敗：`"server_tokens" directive is duplicate`。** 我們的 nginx 站台把
  `server_tokens off;` 放在 http 層級（被 include 檔的最上方）。Debian 13 的原廠 `nginx.conf` 現在自己的
  `http{}` 就有 `server_tokens off;`，同一層級再來一個就是致命 `[emerg]`（舊版 Debian/Ubuntu 是註解掉的、
  所以一直沒衝突）。把 `server_tokens off;` 改放進 `jt-ipam.conf` 與外部反代範本的每個 `server{}` 區塊：
  server 層級會與 http 層級共存/覆寫，在各發行版都正常。已用「父層 `http{}` 先設 server_tokens」的情境跑
  `nginx -t` 驗證。純設定範本改動。

## [0.4.179] - 2026-06-15

### 修正
- **沒有 `~/.nvm` 的主機上，安裝在印完 `Building frontend…` 後靜默中斷**（與 v0.4.178 同一類 `set -e` +
  `pipefail` 雷）。`ensure_node` 裡 `nb=$(find ~/.nvm/... | sort | head -1)`，當 `find` 遇到不存在的目錄
  （或 `head` 對 `sort` SIGPIPE）整個賦值就失敗，`set -e` 下會**沒有任何錯誤訊息**直接結束腳本：Node 沒
  裝、前端沒 build，但看起來只是「停住」。已對這行與其他 pipe-in-`$()` 之處（nvm 探測、admin 密碼產生、
  備份檔查找）補上 `|| true`，讓失敗/SIGPIPE 的管線不再中斷安裝。成功路徑完全不變（管線成功時 `|| true`
  為 no-op），原本能裝好的環境不受影響。純安裝腳本改動。

## [0.4.178] - 2026-06-15

### 修正
- **Debian 13 安裝失敗的真正根因：套件偵測在 `set -o pipefail` 下踩到 `grep -q` 的 SIGPIPE 雷。**
  `apt-cache madison <套件> | grep -q .` 在 madison 輸出多行版本時（例如 trixie 的 `postgresql-17` 會列
  兩筆：17.10 來自 -security、17.9 來自 main）會把套件誤判成「不存在」：`grep -q` 命中第一行就關閉管
  線，`apt-cache` 寫下一行時收到 SIGPIPE（rc 141），`pipefail` 再把整條管線判失敗。於是安裝腳本「看不到」
  原生的 PG 17＋pgvector（其實都在），退回 PGDG 又 FATAL。改用無管線的 `_pkg_installable()`（命令替換＋
  `[ -n ]`），同時套用到 PostgreSQL 與 Python 偵測迴圈。單一版本的發行版（Ubuntu 24.04）只輸出一行、不會
  踩到，所以只在 Debian 13 浮現。純安裝腳本改動。

## [0.4.177] - 2026-06-15

### 變更
- **安裝腳本在退回 PGDG 前先重整 apt 索引並重試。** 若第一次在預設庫找不到「PostgreSQL（>= 16）＋對應
  `postgresql-N-pgvector` 成對」的版本，腳本會先跑一次 `apt-get update` 再檢查，仍找不到才補 PGDG，
  這樣「安裝當下 apt index 還沒更新好」的暫時狀況（Debian 13 明明有原生 PG 17＋pgvector 卻沒被選到的
  推測主因）就會乾淨走原生套件，而不是白繞 PGDG。純安裝腳本改動。

## [0.4.176] - 2026-06-15

### 修正
- **Debian 13（trixie）安裝不再卡在「`postgresql-16-pgvector` 無法安裝」而中斷**（客戶回報）。原本安裝腳本
  只挑「server 套件」再於退路硬寫 PG 16，但 PGDG 對 trixie 目前只出新版（17/18）的 pgvector、沒有
  `postgresql-16-pgvector` → 整支安裝 FATAL。改成挑選「**server 與對應 `postgresql-N-pgvector` 兩者都裝得
  到**」的 PostgreSQL 版本（先在預設庫試 16 → 17 → 18，找不到才補 PGDG 再找一次），不再硬退回 16。
  純安裝腳本改動。

## [0.4.175] - 2026-06-15

### 變更
- **設定檔產生器的服務多選格不再把長標籤折行**：服務多選改用 auto-fill 欄寬（最小 135px），足以容下
  最長的 profile 名稱（`wazuh-dashboard`）並讓每項標籤維持單行，原本只有那一項被折成兩行的情況解除。
- 文件：憑證派送說明改為「憑證檔案可以手動上傳或設定 URL/SFTP 來源定期自動同步」。

## [0.4.174] - 2026-06-15

### 變更
- **暫時隱藏 `jitsi` 與 `coturn` 兩個憑證派送服務類型**：docker-jitsi-meet 尚未正式支援，故服務選單與文件
  都不再列出這兩項（代理端的 profile 程式碼保留為休眠狀態，日後要重新開放很容易）。同時更新文件「畫面導覽」
  （新增一張憑證派送截圖）與功能地圖的「憑證集中保管與派送」分支。

## [0.4.173] - 2026-06-15

### 新增
- **自動抓取的憑證（SFTP/URL 來源）會自動補完整鏈。** 當同步抓到只含葉+中繼的新憑證時，jt-ipam 會在存檔前
  自動組好「中繼+根」的完整鏈（用抓來的檔案，或伺服器系統信任庫的公信根如 ISRG Root X1），這樣每次續簽後
  Zimbra/PDM 等嚴格驗鏈服務都還是驗得過，不用再手動按一次「組合完整鏈」。
- 新增派送 profile **`jitsi`**（docker-jitsi-meet web：`/root/.jitsi-meet-cfg/web/keys/cert.{crt,key}`，
  重啟 jitsi web 容器）與 **`coturn`**（`/etc/coturn/certs/turn.{crt,key}`，root:65534 讓容器內使用者可讀 key；
  重啟 coturn 容器或原生 systemd coturn）。可一台同時派 jitsi + coturn，取代手動 renew 腳本。

## [0.4.172] - 2026-06-15

### 修正
- **派送代理 installer 在 LXC/容器裡不再無聲卡死**（IPv6 路徑死掉或防火牆黑洞時）。curl 改帶
  `--connect-timeout 10 --max-time 60 --retry 2`（IPv6 連不上約 10 秒就退回 IPv4，不再永遠卡住），
  並印出「Downloading agent…」、下載失敗時給清楚錯誤與連線測試提示。

## [0.4.171] - 2026-06-15

### 變更
- 派送代理對 Zimbra 的慢步驟即使沒加 `--debug` 也會印進度（「驗證中… / 部署中… / 重啟 Zimbra
  （zmcontrol restart，可能要幾分鐘）…」），正常執行時不再像當機卡住（zmcontrol restart 本來就要數分鐘）。
- 安裝程式產生的 nginx 站台設定檔（`deploy/nginx/*.conf` → `/etc/nginx/sites-enabled/jt-ipam`）
  註解全部改成**純英文**（在客戶端落地的設定檔不應有中文）。

## [0.4.170] - 2026-06-15

### 修正
- **Zimbra 派送以 root 跑 `zmcertmgr` 失敗**（`zmcertmgr: ERROR: no longer runs as root!`）。改成透過
  `su - zimbra` 執行，並把 cert/chain/key 暫存到 zimbra 可讀的目錄（`/opt/zimbra/ssl/jt-ipam`），
  比照 Proxmox/Zimbra 官方流程。
- 憑證派送現況不再對「實際失敗」的部署顯示「最新」：狀態現在要同時指紋相符**且**回報 ok。

### 新增
- **憑證鏈檢查 + 一鍵修復。** 憑證資訊/檔案視窗會分析每個版本的鏈：「完整鏈」（已鏈到根 CA）、
  「可組合完整鏈」（根在但目前鏈沒帶到 → 按**組合完整鏈**就地修正、指紋不變）、或「缺根 CA」
  （附上如何取得並重新上傳根 CA 的提示）。Zimbra / PDM 等嚴格驗鏈服務需要完整鏈。
- **檔案視窗改為詳細的憑證資訊頁**：網域（SAN）、主體、簽發者、序號、有效期、完整 SHA-256 指紋
  （可複製）、上傳時間，加上各格式下載。
- 憑證、派送代理、憑證派送現況三頁加上**匯出按鈕**（後兩頁原本漏做）。
- 憑證派送現況改為**一個代理一列**、服務彙整在欄位內（如 `pbs, pve`），不再每個 deployment 各一列；
  狀態 hover 會列出每個憑證/服務。

## [0.4.169] - 2026-06-15

### 修正
- **修正 `pdm`(Proxmox Datacenter Manager)profile** 為官方路徑與服務：cert+chain →
  `/etc/proxmox-datacenter-manager/auth/api.pem`、key → `…/auth/api.key`(root:www-data 640),
  重載 `systemctl restart proxmox-datacenter-api.service`。(先前的路徑/服務是錯誤推測。)
- **所有產生的含 sudo 指令都改為會判斷 root。** 抽出共用 `SUDO`(`$([ "$(id -u)" -ne 0 ] && echo sudo)`),
  套用到：派送代理的 dry-run/正式執行指令與安裝/移除一行式、掃描代理安裝一行式、探測工具 `apt install` 提示。
  在本來就是 root、且沒有 sudo 的主機上現在可直接執行。

### 新增
- 派送代理新增 **`--debug`** 旗標(預設關閉)：印出每個執行的指令並顯示 config-test/reload/`zmcertmgr`/
  下載 的完整輸出，方便診斷例如 Zimbra `verifycrt` 失敗(常見原因是憑證鏈缺了根 CA)。

### 變更
- 安裝說明第 3 步改成**先帶到「產生設定檔」工具**(快速路徑)，手動編輯設定降為次要說明。

## [0.4.168] - 2026-06-15

### 修正
- **重要：0.4.167 的條件式 sudo 一行式指令在 root 下會壞。** `$(…)` 在 root 展開成空字串時，後面的
  `VAR=value` 會被當成「指令」而非賦值(`JT_IPAM_URL=…: No such file or directory`)。改用 `env` 當指令字
  (`… | $([ "$(id -u)" -ne 0 ] && echo sudo) env JT_IPAM_URL=… bash`),root / 非 root 都正確。
- AI 對話標題列的動作鈕改為確實靠右(標題列換行時原本會偏左)。

### 變更
- 派送代理的**安裝說明視窗不再重複放完整安裝指令**：每個代理自己的視窗已顯示帶好 key、自動判斷 sudo 的
  一行式指令，安裝說明改為指向那裡，只保留支援作業系統一覽。
- 一行式指令標題由「(root)」改為「(自動判斷 root / sudo)」；「發行版」→「發行版本」。

## [0.4.167] - 2026-06-15

### 修正
- 派送代理的安裝/移除一行式指令改成**只有非 root 時才加 `sudo`**(`$([ "$(id -u)" -ne 0 ] && echo sudo)`)。
  在本來就是 root、且沒有 `sudo` 的主機(Proxmox VE/PBS/PDM 與精簡 appliance 很常見)原本 `| sudo … bash`
  會出 `sudo: command not found`；現在直接以 root 執行。

## [0.4.166] - 2026-06-15

### 修正
- **刪除仍被派送代理選用的憑證會被擋下**(409，並列出使用它的代理名稱)，不再讓代理的可取憑證殘留孤兒 UUID。
  編輯代理視窗對已經是孤兒的項目也改顯示「<id>…（憑證已刪除）」方便移除，不再顯示裸 UUID。

### 新增
- 新增派送 profile:**`pdm`**(Proxmox Datacenter Manager)與 **`wazuh-dashboard`**(OpenSearch Dashboards)。
  Univention UCS 評估後刻意留給手動模式(憑證路徑含 FQDN、且由 UCS 內部 CA 管理，內建固定路徑不適合)。
- 派送代理清單可**依憑證篩選**(篩出可取某張憑證的代理)，與既有的名稱/IP 篩選並列。

### 變更
- 派送代理的「**已部署/回報**」數字改為 hover 顯示實際派送了哪些憑證/服務與狀態。
- **精簡派送代理 installer 安裝完成後的輸出**：改成一段精簡摘要(timer、設定檔狀態、可派送憑證、測試/套用指令、記錄),
  不再一長串。

## [0.4.165] - 2026-06-15

### 變更：表格分頁一致化 + 篩選框對齊
- 把全站共用的 `useTablePagination`(每頁筆數綁使用者偏好、跨裝置同步)套到所有還沒套的 client 端清單表格：
  憑證 + 派送代理表格、唯讀「憑證派送現況」頁，以及進階資源、實體(佈線/電力/VPN)、虛擬化、VLAN/VRF、
  NAT、裝置、掃描代理、群組、權限指派、Wazuh、異常偵測、防火牆別名對應、客戶子表與裝置連接埠等一輪掃過。
  server 端分頁的表格(IP 位址、稽核、使用者、作業、IP 異動)與小型固定設定/整合面板維持不分頁。
- 修正憑證/代理/現況頁的**篩選框**比工具列按鈕矮的問題(工具列按鈕被強制 34px，篩選框改用預設尺寸對齊)。

## [0.4.164] - 2026-06-15

### 新增：憑證的 AI 對話 / MCP 工具
- 新增兩個唯讀 MCP 工具，讓 AI 對話(與外部 MCP 客戶端)能回答憑證相關問題：
  - `list_certificates`：憑證中繼資料（名稱、網域、目前版本指紋、到期日、剩餘天數、版本數、是否自簽、
    自動抓取來源）；`expiring_within_days` 可只列即將到期的。
  - `list_cert_distribution`：派送代理與各站台部署現況(憑證/服務、是否最新或飄移、到期日、代理版本，
    以及同一把 Key 是否被多台主機共用)。
- 兩者皆**唯讀、絕不回傳私鑰 / PEM**，並比照憑證派送現況頁歸為全域基礎設施資料(僅管理員或具全域讀取權限者),
  零權限/部門帳號預設看不到。

## [0.4.163] - 2026-06-15

### 新增
- **自簽憑證手動續簽**：自簽憑證新增「續簽」動作，沿用目前 CN/SAN 重新簽發一張新版本（可調效期天數），
  派送代理下次比對指紋不同就自動更新各站台。
- **同一把 Key 多主機偵測**：代理記錄近期回報來源 IP（migration 0077，`recent_sources`）；同一把 Key 在
  7 天內被多個 IP 回報時，派送代理清單會在來源 IP 旁標示警告，新增代理視窗與安裝說明也提示**一台主機一把 Key**。
- **代理 CLI 選項**：`--help` 用法、`--upgrade`（更新代理自己到 server 最新版後結束，即使 `AUTO_UPDATE=false` 也會更新）、
  `--force`（即使已是最新也強制重新派送）。
- 憑證與派送代理表格新增名稱/IP **篩選框**；唯讀「憑證派送現況」頁（進階）新增欄位選擇、欄位排序、篩選列，
  以及**來源 IP + 代理版本**欄。頁籤加上 icon。

### 變更/修正
- **代理已是最新時也會回報**：原本重設 Key 後的代理會顯示 `0/0`，因為「已是最新」的路徑不回報；
  現在每次執行都回報目前狀態。
- 版本欄「可更新」由文字標籤改成單一 icon，且與版本同列不換行。

## [0.4.162] - 2026-06-15

### 新增：派送代理支援更多網頁伺服器/服務 profile
- 憑證派送代理（以及**產生設定檔**工具與安裝腳本）新增 9 個 profile：
  **caddy / traefik / lighttpd / zoraxy / jetty / exim4 / mosquitto / cockpit / webmin**（原有
  nginx / apache / haproxy / postfix / dovecot / pve / pmg / pbs / zimbra 之外）。每個 profile 都提供固定
  寫入路徑與重載指令；**jetty** 會收到 **PKCS#12 keystore**（`<cert>.p12`），由 `GET /cert-agents/bundle/raw`
  新增的 `part=pkcs12` 提供。

### 變更：安裝說明 UX
- 支援的作業系統/發行版以醒目標籤呈現（Debian/Ubuntu/RHEL 家族/Fedora/SUSE）。
- 修正 curl 一行式指令第一行開頭被縮排一格的問題（行內 `<code>` 改 `display: block`）。
- 隱藏工具列獨立的**設定檔說明**按鈕：設定檔產生改由各代理操作欄的**產生設定檔**功能負責；安裝說明第 3 步
  指向它（並附上該按鈕圖示）。

## [0.4.161] - 2026-06-15

### 新增：憑證檔案檢視與多格式下載
- 憑證列操作欄新增**檔案**鈕：點開列出該憑證各版本（指紋 / 到期日 / 網域 / 目前版本），可逐版本**下載**並選
  格式：完整鏈 / 憑證(.crt) / 中繼鏈 / 私鑰(.key) / 合併 / **DER** / **PKCS#12(.pfx)**（後端用 cryptography 轉檔）。
  含私鑰的格式（key / combined / pfx）逐次寫稽核（`GET /certificates/{id}/versions/{vid}/file?fmt=`）。

## [0.4.160] - 2026-06-15

### 變更
- 憑證 / 派送代理表格操作欄最右側（刪除鈕）加留白，不再貼齊邊緣。
- 憑證已設來源或已有版本時，**「產生自簽」按鈕停用**（避免覆蓋現有憑證），hover 有說明。
- installer 設定檔註解加提示：可到 jt-ipam 用該代理操作欄的「產生設定檔」工具快速產生內容。

### 安全
- 修 Dependabot 警示(GHSA-gv7w-rqvm-qjhr，High)：透過 pnpm override 把 **esbuild 升到 0.28.1**（原 0.25.12
  經 vite 帶入，<0.28.1 有「Deno 模組二進位完整性」漏洞）。屬建置期 dev 相依、且本專案走 Node/vite 不用其
  Deno 安裝路徑，實際不可觸發；升級後前端建置正常通過。

## [0.4.159] - 2026-06-15

### 變更：設定檔產生器更完整
- 每個「憑證/服務」區塊現在會**直接產生該服務的 SSL 設定片段**（如 nginx 的 ssl_certificate /
  ssl_certificate_key、apache 的 SSLCertificate* 等），並對**每個寫入路徑與設定片段都加複製按鈕**。
  pve/pmg/pbs 等讀固定路徑的服務則標示「不需改服務設定」。
- 底部加上**完整的試跑 / 正式執行指令**（含 sudo bash 全路徑）＋複製按鈕，不必再自己拼。
- 服務勾選改為**整齊的格狀排列**。

### 新增：派送代理可編輯 / 啟用切換
- 派送代理操作欄新增**編輯**鈕：可事後改名稱、**調整可取憑證範圍**（之後要多放幾個網站直接加）、啟用狀態。
- 「啟用」欄改成**開關**，一鍵停用 / 啟用。
- 「可取憑證」欄滑過去顯示**是哪些憑證**（名稱）。
- 「重設 Key」「檢視 Key」提示文字標明是**代理連線用的 Key（非 SSL 憑證）**。
- 安裝說明步驟 3 提示可用操作欄的「產生設定檔」工具（附 icon）；工具列移除「設定檔說明」按鈕（改由安裝說明內進入）。

## [0.4.158] - 2026-06-15

### 新增：派送代理頁多項改善
- **設定檔產生器**（操作欄工具鈕）：選憑證（此代理範圍內）＋勾選服務（nginx/apache/pve…可多選）即自動產生
  快速模式設定；可展開「進階/手動模式」填自訂路徑。即時預覽 ＋ 一鍵複製，貼到主機設定檔即可。
  下方並**列出快速模式憑證會寫到主機的完整路徑與檔名**（每個 cert/key/chain），方便把服務設定指過去。
- 「已部署 / 回報」欄加 tooltip 說明（成功套用數 / 代理回報的派送總數）。
- **安裝說明瘦身**：把設定檔格式說明拆成獨立的「**設定檔說明**」按鈕，安裝說明只留安裝/移除步驟。
- **顯示伺服器最新代理版本**：派送代理頁工具列顯示 server 端目前 agent.sh 版本（`GET /cert-agents/server-version`）。
- 派送代理資訊視窗的「關閉」按鈕補上 icon。

## [0.4.157] - 2026-06-15

### 變更
- installer 設定檔範例的 `DEPLOY_1_CERT` 改用通用佔位符 `example.com`（RFC 2606 保留網域），不再放真實憑證
  名稱；真實可派送的憑證名稱仍列在上方「This agent is allowed to deploy」清單供使用者替換。

## [0.4.156] - 2026-06-15

### 變更：installer 自動帶出此代理可派送的憑證名稱
- 安裝時 installer 會用代理金鑰向 server 查「這把代理可派送哪些憑證」，把實際的憑證名稱**列在設定檔註解
  並預填到 `DEPLOY_1_CERT` 範例**，使用者不必再猜 `DEPLOY_<N>_CERT` 要填什麼（＝jt-ipam 憑證頁的名稱）。
- 安裝/重跑結束時也會印出此代理可派送的憑證清單（設定檔已存在時不覆蓋，但會印清單供參考）。

## [0.4.155] - 2026-06-15

### 修正
- 派送代理表格：版本欄「可更新」標籤改為**可換行**並加寬欄位，不再溢出到「來源 IP」欄。
- 名稱與最後回報兩欄都設為彈性，多餘寬度由兩欄平分，名稱欄不再獨自過寬。

## [0.4.154] - 2026-06-15

### 變更
- 派送代理設定檔範本重新分成兩區塊：**快速模式**（優先）與**手動模式**。快速模式的註解直接列出**每個 profile
  會把 cert / key / chain 寫到哪個路徑與檔名**，並附上對應的 nginx / apache 指令，讓你知道要把服務設定指到哪。

## [0.4.153] - 2026-06-14

### 變更
- 派送代理設定檔範本的註解**完整列出所有內建 profile**（nginx / apache / haproxy / postfix / dovecot /
  pve / pmg / pbs / zimbra / generic），含各自的預設檔案路徑與重載指令，打開設定檔就看得到能用哪些。

## [0.4.152] - 2026-06-14

### 變更
- 派送代理設定改以 `DEPLOY_<N>_PROFILE`（服務）為主，**重載指令由 profile 提供**，一般情況不必再寫
  `DEPLOY_<N>_RELOAD`。可只設「憑證 + 服務」，或再加自訂路徑（`FULLCHAIN`/`KEY`…）覆寫位置但仍沿用 profile
  的重載；`DEPLOY_<N>_RELOAD` 降為自訂服務時才用的進階覆寫。範本與安裝說明同步更新。

## [0.4.151] - 2026-06-14

### 變更：派送代理設定改一行一個設定
- 派送代理設定檔從一行擠一堆（`DEPLOY_1="cert=..; profile=..; fullchain_path=.."`）改成**一行一個設定**的
  `DEPLOY_<N>_*` 群組，好讀好改：
  - `DEPLOY_1_CERT=`（要派送的憑證）、`DEPLOY_1_FULLCHAIN=`（憑證檔路徑）、`DEPLOY_1_KEY=`（私鑰路徑）、
    `DEPLOY_1_RELOAD=`（重載指令）；另有 `DEPLOY_1_CHAIN/CRT/COMBINED/TEST` 可選。
  - 或只設 `DEPLOY_1_CERT=` ＋ `DEPLOY_1_PROFILE=nginx`（內建 profile 用固定路徑）。
- installer 設定檔範本、安裝說明彈窗範例同步更新。已對 prod 實機驗證新格式 dry-run ＋ 真套用。

## [0.4.150] - 2026-06-14

### 變更
- 派送代理腳本（`jt_ipam_cert_agent.sh` 與 installer）全部改英文（註解、終端輸出、設定檔範本），
  比照 `scripts/*.sh` 慣例：在客戶終端機執行的腳本不夾中文。
- installer 新增**移除**模式：`JT_IPAM_UNINSTALL=1` 會停用並移除 timer / service、代理程式、設定檔與狀態
  （已派送到各服務的憑證檔保留不動）；安裝說明彈窗加上「移除派送代理」的一行式指令。

## [0.4.149] - 2026-06-14

### 新增：派送代理可再次檢視 Key 與安裝指令
- 派送代理的 enroll key 現在除了存 hash，另以 AES-GCM 加密儲存，**之後可在列表的「檢視」再次取得**
  （管理員限定，`GET /cert-agents/{id}/key`）。操作欄新增「檢視」按鈕，點開顯示 Key ＋ 一行式安裝指令
  （已含 key）＋複製按鈕。
- 建立 / 重設 Key 的視窗也一併顯示一行式安裝指令；「離開後無法再取得」改為「之後可在列表按『檢視』再次取得」。
- 刪除代理時一併清掉加密儲存的 Key。
- 舊版建立、未儲存明文的代理檢視會回提示，請改用「重設 Key」。

## [0.4.148] - 2026-06-14

### 變更
- 按下「自動產生並安裝金鑰」後，「登入私鑰」欄位改為唯讀（disabled）並顯示「已由 jt-ipam 產生並儲存」，
  避免使用者誤以為還要自己貼私鑰。

## [0.4.147] - 2026-06-14

### 修正
- 憑證表格欄寬：操作欄改 `fixed: "right"` 釘在右側（視窗再窄也不會被推出畫面），加寬到容得下全部 icon；
  名稱與網域兩欄設為彈性平分多餘寬度。
- 繁中文案改用全形標點（，。；：（）「」），並把對岸用語改成台灣慣例：回滾→還原、一次性→單次、
  原子覆蓋/原子寫入→不中斷換檔/不中斷寫入（派送代理安裝說明、來源設定、代理腳本註解等）。

## [0.4.146] - 2026-06-14

### 變更：派送代理改純 bash（移除 Python / PyYAML 相依）
- 派送代理重寫為**純 bash**(`jt_ipam_cert_agent.sh`)，只相依 **curl + coreutils**，不再需要 Python / jq / YAML。
  設定檔改 `KEY=VALUE`(`/etc/jt-ipam-cert-agent/config`,`DEPLOY_N="cert=..; profile=.."`);profiles / 原子寫入 /
  config-test / reload / 回滾 / `--dry-run` / 自我更新 全部保留。
- 後端配合純 bash:`GET /cert-agents/check?format=text`(逐行，免解 JSON)、新增
  `GET /cert-agents/bundle/raw?cert=&part=cert|key|chain|fullchain|combined`(直接回原始 PEM,`curl -o` 寫檔，
  附 `X-Cert-Fingerprint` header)、`POST /report` 兼收 TSV。下載端點改 `agent.sh`，版本/自我更新比對改 `.sh`。
  installer 不再裝 python3-yaml。
- 安裝說明彈窗重新排版(編號步驟 + 留白)，需求改「純 bash，只需 curl + coreutils」。

## [0.4.145] - 2026-06-14

### 修正 / 變更
- 憑證 / 派送代理表格補上 `:scroll-x`(對齊全站作法)：名稱欄不再過寬撐版、操作欄不再被推出畫面右側；
  視窗較窄時改為水平捲動而非裁切。
- 憑證來源類型選擇器：**被選中的類型整顆填綠底白字**(原本只有細邊框，看不出選了哪個);
  「不自動（手動上傳）」文字精簡為「**手動上傳**」。

## [0.4.144] - 2026-06-14

### 變更
- 憑證 / 派送代理操作欄按鈕改**靠左對齊**（移除置中），與全站其它列表頁一致。

## [0.4.143] - 2026-06-14

### 修正：commit 後序列化的一類 500（流程檢查找出）
- `updated_at` 有 SQL 端 `onupdate=func.now()`,UPDATE flush 後該欄過期；憑證模組數個端點 commit 後直接
  `model_validate` ORM 物件 → 同步情境 lazy IO `MissingGreenlet` 500。補上 commit 後 `session.refresh`
  (與其它端點一致):`PATCH /certificates/{id}`、`PATCH /cert-agents/{id}`、`POST /cert-agents/{id}/rotate-key`
  (v0.4.142 已先修 `PUT /certificates/{id}/source`)。

### 變更：自動產生金鑰時直接登入主機安裝公鑰
- 既然 jt-ipam 已有 SFTP 登入密碼，「自動產生金鑰」現在會**直接用密碼登入主機，把公鑰寫進
  `~/.ssh/authorized_keys`**(冪等、不重複)，免使用者手動貼。安裝成功顯示「已安裝」；沒有密碼或安裝失敗
  則金鑰仍已產生，退回顯示公鑰供手動貼上並附原因(`POST /certificates/{id}/source/ssh-keypair` 改收來源
  設定 + 回 installed/message)。

## [0.4.142] - 2026-06-14

### 修正
- **設定 SFTP/URL 來源儲存時 500**(MissingGreenlet):`PUT /certificates/{id}/source` commit 後
  `model_validate` 在同步情境觸發 lazy IO → 改 commit 後 `session.refresh(cert)` 再序列化。

### 新增：憑證來源測試連線 + 自動產生 SSH 金鑰
- 來源設定加「**測試連線**」鈕：以表單目前內容(密碼/私鑰留空＝沿用已存)實際試連 URL / SFTP,
  回成功訊息或可讀失敗原因，不存檔(`POST /certificates/{id}/source/test`)。
- SFTP 登入私鑰加「**自動產生金鑰**」鈕：jt-ipam 產生 ed25519 金鑰對、私鑰 AES-GCM 加密儲存(不回明文),
  回**公鑰**供貼到 SFTP 主機 `authorized_keys`(`POST /certificates/{id}/source/ssh-keypair`)。

### 變更
- 憑證 / 派送代理操作欄按鈕改 **icon-only + hover tooltip**(與全站列表一致)、欄寬收緊並置中，
  解決過寬左空、右側溢出、icon 偏左問題。

## [0.4.141] - 2026-06-14

### 修正 / 變更
- 「系統有更新」重新整理橫幅的 icon 與文字未垂直置中：icon 改置中於 16×16 框、容器與文字 `line-height:1`。
- 憑證表格「到期」欄拆成「**到期日**」與「**剩餘天數**」兩個獨立欄位（各自可排序、可選擇）。
- 憑證 / 派送代理表格操作欄 icon 改**置中**（欄位 `align:center` + NSpace `justify:center`）。

## [0.4.140] - 2026-06-14

### 變更：憑證自動抓取來源設定 UX
- SFTP 來源設定釐清：「**登入密碼**」/「**登入私鑰（SSH 金鑰，PEM）**」獨立成「SFTP 登入認證」區塊
  並移到帳號下方，加說明「用來登入 SFTP 主機，密碼或 SSH 私鑰二擇一(私鑰優先)；憑證本身的私鑰是
  下方 key_path 遠端檔案，與此無關」。遠端檔案路徑(cert_path/key_path/chain_path)另成一區。
  (後端早已支援 SSH 私鑰登入，只是欄位位置/命名易誤解為憑證私鑰。)
- 來源類型「不自動」改顯示「**不自動（手動上傳）**」，讓使用者知道仍可手動上傳 / 貼上 / 自簽。

### 變更：憑證 / 派送代理表格比照全站
- 兩張表格欄位**可排序**(autoSort)、加**欄位選擇器**(ColumnPicker，偏好存後端跨裝置同步)。
- 操作欄按鈕改 **icon + 文字**，欄寬不足時自動收成**只剩 icon**(col-actions 容器查詢，hover 仍有提示)。

## [0.4.139] - 2026-06-14

### 新增：派送代理版本顯示與自我更新
- 管理頁「派送代理」分頁新增**版本號**(落後 server 時標「可更新」並提示)與**來源 IP** 欄位，
  比照掃描代理。
- 派送代理新增**自我更新**:`/check` 回傳 server 端 agent.py 的 sha256，代理比對自己不同就下載新版、
  原子覆蓋並以新版重新執行(下載後驗 sha 才覆蓋，失敗只記錄不中斷部署)。config 設
  `auto_update: false` 可停用。
- 唯讀「憑證派送現況」頁(`GET /cert-agents/status`)一併回傳 `last_source_ip` /
  `server_agent_version`。

## [0.4.138] - 2026-06-13

### 新增：憑證自動抓取來源
- 憑證除了上傳 / 貼上 / 自簽，現在可設**自動抓取來源**：系統定期(或按「立即抓取」)從來源拉續約後
  的 bundle,**只有內容真的變了才存新版**，fingerprint 與目前版本相同就跳過(不處理)。來源若沒
  提供私鑰，沿用目前版本的 key(多數續約不換 key)。
- 來源：**URL**(走 SSRF 防護的 safe_http)與 **SFTP**(asyncssh;host 先過 SSRF 封鎖清單)。帳密
  (SFTP 密碼 / 私鑰)AES-GCM 加密(`encrypted_secret`)、不回明文。新增 migration `0076`。
- 端點：`PUT /certificates/{id}/source`、`POST /certificates/{id}/fetch-now`;sync timer 依各憑證
  間隔自動抓取。前端：每張憑證的來源設定(URL/SFTP)+「立即抓取」，並顯示上次抓取錯誤。
- CIFS / NFS 暫不做(backend 非 root 無法掛載)；請改用預掛路徑或 URL/SFTP。

## [0.4.137] - 2026-06-13

### 修正
- **憑證頁 405 /「伺服器發生錯誤」(憑證 API client 路徑漏 /api/v1)**：`certificates.ts` 的
  API 呼叫(以及 `integrations.ts` 的重疊網段檢查)漏掉共用 axios client 需要的 `/api/v1` 首碼
  (它的 baseURL 是 `/`)，導致請求打到 SPA 路徑(`/certificates`、`/cert-agents`)→ nginx 對
  POST 回 405、對 GET 回 index.html。已全部補上正確首碼。憑證管理頁、派送代理、產自簽、進階現況
  頁都正常了。
- 補上憑證/代理「儲存」按鈕漏掉的 icon。

## [0.4.136] - 2026-06-13

### 憑證派送：體驗
- 憑證版本上傳新增**貼上 PEM 文字**(憑證 / 私鑰 / 中繼)選項，與上傳檔案二選一(對話框上方切換)。
- 進階選單的唯讀憑證頁標籤改與管理頁一致(憑證派送)。

## [0.4.135] - 2026-06-13

### 憑證派送：後續補強
- **跨發行版 agent 安裝器**：cert-agent 安裝器自動偵測套件管理器(apt / dnf / yum / zypper),
  支援 Debian 11/12/13、Ubuntu 22.04/24.04/26.04、RHEL / Rocky / AlmaLinux / CentOS、Fedora、
  openSUSE/SLES(皆 systemd);PyYAML 依各發行版正確套件名安裝。
- **新增 profile**：加入 `pbs`(Proxmox Backup Server:`proxy.pem`/`proxy.key`，重載
  `proxmox-backup-proxy`);`apache` profile 改為重載 `apache2` 或 `httpd`(哪個有用哪個),
  Debian/Ubuntu 與 RHEL/SUSE 都能用。
- **「安裝說明」按鈕**(派送代理分頁，比照掃描代理)：一行式安裝指令、設定檔範例、支援的發行版、
  `--dry-run` 提示。
- **進階下的唯讀憑證現況**：非管理員的唯讀檢視者(具萬用讀取)現在可在「進階」看各代理的派送現況
  (最後更新、有效日、到期日、剩餘天數、是否最新/飄移)。新增 `GET /cert-agents/status`
  (`require_global_read` 把關)。

## [0.4.134] - 2026-06-13

### 修正
- **Debian 12 加 PGDG repo 時若 keyring 檔已存在會失敗（客戶回報）**：安裝腳本把
  `gpg --dearmor` 寫到 `/usr/share/postgresql-common/pgdg/apt.postgresql.org.gpg`（那是
  `postgresql-common` 套件自己的檔）。該檔已存在時 gpg 會跳「File exists. Overwrite?」、
  非互動下直接失敗 → 金鑰沒寫成 → PGDG 簽章無效 → `postgresql-16-pgvector` 變「not installable」。
  現在改寫到自有的 `/etc/apt/keyrings/jt-ipam-pgdg.gpg` 並加 `gpg --dearmor --yes`（不撞檔、可重入）。
  已在 Debian 12 容器端到端驗證。

### 新增：憑證集中保管 + 派送（商業憑證一次上傳、派到所有站台）
- 集中保管商業憑證，搭配 pull 模型的派送代理。續約後只要上傳一次 bundle(crt/key/chain),
  各站台代理會自動取走新版、寫到正確路徑、跑 config-test、重載服務，失敗自動回滾。
- **後端**:migration `0075`(`certificates` / `cert_versions` / `cert_agents`)；私鑰以 AES-GCM
  加密儲存，任何管理 API 都不回傳明文。`/certificates` admin CRUD + `POST /{id}/versions`
  (驗證 key↔cert 配對、SAN/效期，擋不配對/過期/重複)+ **`POST /{id}/self-signed`**
  (產生自簽憑證，可自訂 CN/SAN/天數，商業憑證還沒到時先頂著)。`/cert-agents` admin CRUD +
  key 輪替，以及 agent 協定(`X-Agent-Key`):`check` / `bundle`(解密私鑰，scope 限定、逐次稽核)
  / `report`。
- **代理**(`agent/jt_ipam_cert_agent.py` + 安裝器):pull 模型，內建 service profiles
  (nginx / apache / haproxy / pve / pmg / postfix / dovecot / zimbra / generic)，原子寫入 +
  時間戳備份 + config-test gate + 回滾，冪等，並支援 **`--dry-run`**。設定是每台主機一份小 YAML,
  列出哪些憑證用哪個 profile 派送。
- **監控**：每日到期告警 +**飄移偵測**(某代理回報的指紋不是目前版本 → 那台沒換成功)走既有
  通知/鈴鐺。
- **前端**：憑證管理頁(上傳、產自簽、版本/到期狀態、代理 + 一次性 key、scope)。

## [0.4.133] - 2026-06-13

### 修正
- **最小化 Debian 12 / 13 容器安裝失敗（客戶回報）**。乾淨容器映像上兩個缺口：
  - 「加 PGDG repo」那步用 `curl | gpg`、後面 PostgreSQL 設定全用 `sudo -u postgres`，但
    `ca-certificates` / `curl` / `gnupg` / `sudo` 不保證存在（最小化 Debian 容器常拿掉）。
    Debian 12 預設庫是 PG15、必走 PGDG → 在 `curl` 那步失敗；補完 PG 後又卡在
    `sudo: command not found`。現在開頭就先把這四個裝齊。
  - 搭配 v0.4.131 的 `apt-cache madison` 版本偵測，現在的對應是：Debian 12 → PGDG 裝 PG16；
    Debian 13 → 用發行版自帶的 PG17（+ `postgresql-17-pgvector`，不必 PGDG）；Ubuntu 24.04 →
    自帶 16；Ubuntu 26.04 → 自帶 17/18。app 對 PG 16/17/18 皆相容。

## [0.4.132] - 2026-06-12

### 修正
- **CSV 實際匯入 500（客戶回報 / issue #4）**：匯入端點把 `subnet.cidr`（asyncpg 回傳的
  `IPv4Network` 物件，不是 str）當成背景作業的 VARCHAR `target_label` → asyncpg `DataError`。
  dry-run 不受影響（不會 spawn task），所以「模擬匯入正常、實際匯入 500」。已用 `str()` 轉型。
- **IP 申請列表在有手動指定 IP 時 500（issue #4）**：asyncpg 從 `INET` 欄位回傳 `IPv4Address`，
  但 `IPRequestRead.requested_ip` 宣告為 `str`，Pydantic 驗證失敗 → 整個列表頁 500。比照
  `IPAddressRead.ip` / `SubnetRead.cidr` 既有作法加 `mode="before"` 強制轉 str。
- **掃描代理無法回傳主機名稱（客戶回報）**：回報帶 rdns/NetBIOS/mDNS/OS 主機名稱時，對「新發現
  的 IP」會 500。session `autoflush=False` + UUID 由 DB 端產生，剛 add 的 `IPAddress` 此時 `id=None`，
  `apply_observation` 建 hostname 觀測 FK row 時違反 `NOT NULL`。改成建立 IP 後立即 flush，讓
  id 先有值。（只有 icmp+arp 的回報不受影響，因為不會呼叫 `apply_observation`。）
- **一併修補同類 asyncpg INET/CIDR 當 str 的隱性 bug**：其他以 `model_validate(ORM)` 組裝、漏掉
  轉型的 read schema，包括 `APITokenRead.last_used_ip`、`VMInterfaceRead`（`primary_ip`/`mac`）、
  `ARPEntryRead`/`FDBEntryRead`（`ip`/`mac`）。

## [0.4.131] - 2026-06-12

### 修正
- **Ubuntu 26.04 安裝失敗（客戶回報）**：安裝腳本原本寫死 `postgresql-16`，但 Ubuntu 26.04
  預設庫沒有 PG 16（改出 PG 17/18）。舊的退路會去加 PGDG 對應「新發行版 codename」的庫，而
  PGDG 對剛發布的 Ubuntu codename 常延遲數月才上架 → `apt-get update` 404、整個安裝中斷。
  現在改成偵測「已啟用的庫裡可用的 PostgreSQL 版本」（優先 16，否則用發行版自帶的 17/18…）
  並安裝對應的 `postgresql-N-pgvector`；只有在完全找不到 `postgresql-N`（>=16）時才退回 PGDG。
  app 對 PG 16/17/18 皆相容。Python 偵測也加入 `python3.14`（Ubuntu 26.04 預設）。

### 修正
- **ARP 紀錄保留**：`arp_entries` 原本只新增/更新、從不回收，長期會無限累積（MAC↔IP 變動、
  來源 device 被刪的孤兒 row 都各留一筆）。同步排程現在每輪刪除 `last_seen_at` 超過
  `ARP_RETENTION_DAYS`（預設 30 天；設 0 停用）的舊 ARP，含孤兒 row。

### 新增
- **整合設定頁的重疊網段警告**：當存在重疊網段（同一 IP 可能出現在多個子網路）且某整合
  （LibreNMS / OPNsense / Wazuh / Proxmox / AdGuard / DNS）未設定限定子網路範圍時，設定表單
  會顯示警告：同步可能把存活狀態/DHCP/MAC 標到錯誤單位的同 IP，並引導去設定關聯子網路範圍。
  新增 `GET /subnets/overlaps/exists`（admin）。

### 說明
- 沒有新的重複 IP/重複 ARP 風險：`ip_addresses` 對 `(subnet_id, ip)` 唯一；`arp_entries` 以
  `(ip, mac, device_id)` upsert；只有 LibreNMS 會寫 ARP（scanner 與 OPNsense 只 stamp 既有 IP）。
  重疊網段下「同 IP 字串跨子網路多筆」屬設計上正常。

## [0.4.129] - 2026-06-11

### 安全性
- **RBAC IDOR 修補**：多個詳細資料/彙整端點只憑物件 id 取資料、未做物件層級可見性檢查，
  讓任何已登入帳號都能讀到範圍外的物件：`GET /devices/{id}` 及其子資源（`/integrations`
  會洩漏 Wazuh CVE 數量＋Proxmox VM，另含 `/librenms`、`/vlans`、`/relations`）、
  `GET /customers/{id}` 與 `/{id}/summary`（傾印整個客戶資產）、`GET /racks/{id}/diagram`。
  以上全部改為需要物件 `read` 權限（無權限回 404）。MCP `get_topology` 工具不再把整張拓樸
  洩漏給受限帳號（原本漏傳 `user` 過濾），並歸為全域讀取；REST `GET /topology` 也補上
  `require_global_read` 一致化。
- **OIDC ID Token 驗簽**：callback 原本只把 ID Token base64 解開就信任其 claims（含決定
  admin 提權的 `groups`），未驗簽章。現在改用 provider 的 JWKS 驗證 ID Token（簽章＋
  `aud`/`iss`/`nonce`）後才信任 claims；驗證失敗則退回只用 userinfo，不信任未驗的 groups。
- **CSV 匯出公式注入**：IP 位址 CSV 匯出對以 `= + - @`/tab/CR 開頭的欄位前置跳脫，
  避免試算表把內容當公式執行。

### 修正
- **整合同步韌性**：`jt-ipam-sync.py` 在每個整合的例外處理寫 `last_error` 前先 rollback；
  單一整合失敗（例如 AdGuard 在重疊網段上 `MultipleResultsFound`）不再中斷整輪同步。
- **重疊網段**：AdGuard 同步（`sync_clients` / `sync_rewrites`）與 MCP ARP 查詢以
  `scalar_one_or_none()` 比對 `IPAddress.ip`；重疊網段下同一 IP 會有多筆 → `MultipleResultsFound`。
  改用 `limit(1)` + `first()`。
- **UCS 以外的 DNS 伺服器連線測試**：BIND 9（dnspython `OSError`/連線被拒）、Windows DNS
  （WinRM/`requests` 例外）、PowerDNS 與 OPNsense Unbound（認證失敗回非 JSON）會漏出原始例外，
  而 `/dns/servers/{id}/test` 端點沒接到 → 變成無訊息的 500。各 adapter 現在把這些包成
  `DNSAdapterError`，端點也加了安全網把任何非預期錯誤轉成可讀的 502。

### UI / 文件
- 修正區段詳細資料頁缺少的 i18n key（「顯示順序」原本顯示原始 key）。
- 通知「全部標為已讀」與群組成員操作補上錯誤提示。
- 用詞：繁中文件 plugin 一律用「外掛」（不用「插件」）。

## [0.4.128] - 2026-06-10

### 修正 / 改善
- **外部反向代理 + OIDC / Microsoft 365(Entra ID) 登入**：OIDC/SAML callback 後前端能正確解析
  網址 fragment 裡帶回的 token（原本會被忽略、卡在登入頁）；後端合併 **ID Token** 的 claims，
  因為 Entra ID 的 `groups` 只在 ID Token、不在 Graph userinfo，補上後管理員群組才比對得到。新增
  `deploy/nginx/jt-ipam-external-proxy.{conf,snippet}` 外部代理模式範本（HTTP-only、不送 HSTS、
  `X-Forwarded-Proto` 透傳）；README 新增「模式 C：外部反向代理」與 `APP_PUBLIC_URL` 等設定提醒。
- **安裝（Ubuntu 24.04）**：`ensure_node` 不再把 NodeSource 安裝輸出丟 `/dev/null`，且安裝後**驗證
  Node ≥ 18**，否則直接停止並印出手動補裝指令，修「Node 安裝靜默失敗、前端沒 build、卻看似安裝成功」。
- **AI 對話**：Ollama 未啟用 / 連不上 / 設定錯時，改顯示**友善且可行動**的錯誤訊息（指向 管理 → LLM / AI），
  不再是 `Ollama is disabled` / `transport: …` 這類難懂字串。
- **電路**：編輯時「關聯裝置」下拉空白修復（裝置查詢 `page_size` 超過後端上限被擋）；電路表格新增
  「關聯裝置 / 說明」欄（欄位選擇器可選），狀態欄改顯示中文（active → 使用中）。
- **掃描代理 / 裝置詳細資料**：表格欄寬收緊，操作欄不再被擠出右側、空欄不再吃滿寬度、MAC 與時間不再折行。
- **NAT 規則**：從頂層選單移到「進階」群組；點某一列改為**唯讀檢視**（欄位禁用），編輯改走操作欄鉛筆鈕。
- **更新提示橫幅**：改為有框 + 陰影、整塊可點的方塊、SVG icon（非 emoji），文案改「系統有更新，請按此重新整理載入最新版本」。
- **全站表格每頁筆數**改為記住使用者偏好（`user_preferences.page_size`，跨裝置同步）。

## [0.4.114] - 2026-06-09

### 新增 / 改善
- **DNS 記錄頁**：可依伺服器 / 型別篩選（型別下拉帶筆數統計）、來源欄顯示**來源 DNS 伺服器**、IP 對應
  改用**實際 IP 值**查 `ip_addresses`（修「子網路裡明明有、卻顯示查無對應」）、欄位選擇器；DNS 同步只
  保留 **A / AAAA / PTR**（IP↔名稱對應用途），不再存 CNAME/MX/TXT 等。
- **IP 位址**：新增 `in_dhcp_lease`（migration 0074）由 OPNsense DHCP lease 同步**自動標記/撤銷**；
  phpIPAM 匯入來源改標 `phpipam`（原本一律誤標「手動」）；OPNsense DHCP/ARP 同步加上防火牆關聯子網路
  範圍 + `limit(1)`，修重疊網段同 IP 的 `MultipleResultsFound` 整批 crash。
- **全域搜尋**：支援**部分 MAC 首碼**（如 `bc:24`）；DNS 記錄搜尋結果改導向「進階 → DNS 記錄」並把名稱代入搜尋。
- **機櫃**：合併單卡也能匯出 **SVG / PNG / draw.io**（整機房多櫃並排）；draw.io 方塊改**直角**與畫面一致。
- **AI 對話**：零相依 Markdown 渲染器支援 **GFM 表格**（修表格亂掉）。
- **MCP**：新增 `list_dns_records` 工具；AI 回答「某子網路還有幾個可用 IP」改呼叫實際資料而非純 CIDR 算術。
- **IP 申請審核通知信**：加上**可點連結**（未登入先導登入、登入後自動返回審核頁）。
- IP 異動記錄的 `switch_port` 顯示改「**裝置@埠號**」。

## [0.4.113] - 2026-06-09

### 新增：IP 申請審核關卡 + 通知
- **可設定的審核政策**（管理 → IP 申請審核設定），四種模式供各站台選用：僅管理員；管理員 +
  指定使用者/群組（單關卡，任一核准）；**多組會簽**（多關卡、不分先後、全部都要核准）；
  **依序多關卡**（有序關卡，每關各自指定審核人，須逐關通過）。另有「是否允許自核」職責分離
  開關。逐關核准記錄存於新表 `ip_request_stage_approvals`（migration 0073）。核准/駁回端點
  改依政策授權（不再只看是否為 admin）。
- 申請詳細資料頁顯示**關卡進度**（哪些關卡已過、目前待哪一關）；依序模式下，輪到某關才通知該關審核人。
- IP 申請清單對審核人的待審項目直接提供 **核准 / 駁回** 按鈕（不必點進詳細資料）。
- 申請詳細資料頁全面中文化；顯示子網路 CIDR（可點）與「**將配發的 IP**」：含系統自動挑的第一個
  空位，且**審核人可在核准前改成別的 IP**。
- **審核人通知**：申請送出時，每位審核人會收到站內鈴鐺通知；若已啟用 Email 管道也會收到信。
- **通知發送設定**（管理 → 通知發送設定）：Email/SMTP 管道（主機/埠/TLS/帳密/寄件者，密碼
  加密儲存，可寄測試信）。Telegram / Slack / Teams / Nextcloud / Zulip 顯示「開發中」。

### 新增：DHCP
- 子網路詳細資料在有 OPNsense DHCP 發放範圍時多顯示 **DHCP 發放範圍** 欄（無資料則不顯示），
  IP 清單並新增 **只看 DHCP** 篩選。

### 新增：DNS 記錄（進階 → DNS 記錄）
- 新頁面列出從整合 DNS Server 取回的記錄，可搜尋、**用 IP 反查**對應記錄（正解 A/AAAA 或該 IP
  的 PTR），以及**只看「沒有對應 IPAM IP」的** A/AAAA 記錄。

## [0.4.112] - 2026-06-09

### 修正
- **人工編輯的 MAC 未受同步覆寫保護。** 不像 hostname（會記一筆 `manual` 觀測），在 UI
  改 IP 的 MAC 只設了 `ip.mac`、沒標 `mac_source="manual"`，導致下次掃描 / ARP 同步可能
  把它蓋掉。IP 編輯端點現在會在人工改 MAC 時標記 `mac_source="manual"`（ARP 優先序最高），
  清空 MAC 時一併清掉來源。
  （hostname 的人工 vs 優先序流程已端到端驗證正確；若人工填的主機名稱看似消失，多半是
  瀏覽器跑到舊的 SPA bundle，請強制重新整理，而非後端問題。）
- IP 申請工具列：狀態篩選下拉是 `small`、旁邊按鈕是預設大小，導致下拉較矮 → 調成同高。

## [0.4.111] - 2026-06-08

### 安全（MCP 逐物件 RBAC 範圍）
- 多個 MCP/AI 清單工具會回到使用者可見範圍以外的資料。`list_racks` /
  `list_locations` / `list_sections` / `list_customers` 現在依逐物件可見性過濾列；
  `recent_ip_changes` 限定可見子網路；`get_customer_summary` 對不可見客戶回查無；
  `stats_overview` 的逐物件計數依範圍縮放，且對無全域讀取者不洩漏全域基礎設施計數。
  `dns_lookup` 改歸類為全域基礎設施工具。
- 新增回歸測試（`test_mcp_rbac_scope.py`）：零權限全擋、部門帳號擋全域工具、清單列
  範圍過濾、stats 計數縮放。

## [0.4.110] - 2026-06-08

### 修正（create-admin CLI）
- 當指定的帳號名稱命中某帳號、而 email 命中另一個帳號（或同一 email 被多個帳號共用）時，
  `create-admin` 會以 `MultipleResultsFound` 崩潰。改成分開查 username 與 email，遇到衝突
  時回清楚的錯誤而非崩潰。
- `--force-update` 現在會把指定的 username/email 一併寫回該帳號；先前只重設密碼，導致
  帶了新的 `--email` 卻被忽略、畫面仍顯示舊位址。

## [0.4.109] - 2026-06-08

### 新增（MCP / AI 工具）
- **10 個新 MCP 工具**，補上先前 AI 查不到的實體：`list_circuits`、`list_providers`、
  `list_asns`、`list_tenants`、`list_contacts`、`list_ssids`、`list_cables`、
  `cable_trace`、`list_power`、`list_wazuh_agents`。

### 變更（MCP 欄位跟上近期功能成長）
- `list_subnet_ips` 補回 `effective_status`（上線/離線）與 `os_family`。
- `list_nat` 解析出真正的來源/目的 IP，並加入介面、別名、disabled/no_rdr、ip_version
  （原本只有名稱/協定/埠）。
- `get_subnet_detail` 補 scan_method、掃描代理、VRF、上層子網路、是否歸檔。
- `get_device` 補單位、fqdn、地點、說明、電源埠；`list_devices` 補單位 + fqdn。
- `list_vms` 補租戶/主要 IP/裝置 + 網路介面。
- `get_ip_detail` 補 `effective_probes`；`list_customers` 補 title/address；
  `stats_overview` 加計 VM / 電路 / 供應商 / ASN / 租戶 / 聯絡人 / 佈線。

### 安全（MCP RBAC 收斂）
- MCP HTTP/stdio 的 `tools/call` 先前**完全沒有**可見性閘。現在 MCP 協定與 NL chat
  共用同一個 `authorize_tool`：零權限帳號擋掉所有資料工具；全域基礎設施工具
  （VLAN/VRF/NAT/防火牆/DNS/VM/VPN/電路/佈線/電力/Wazuh…）需 admin 或萬用讀取；
  異動工具需 admin。`tools/list` 與 LLM 工具清單都依可呼叫範圍過濾。

## [0.4.108] - 2026-06-07

### 修正
- **掃描代理回報主機存活後，「實際狀態」仍卡在「離線」。** 代理 `/report` 端點只更新
  `last_seen_scanner`，卻沒有重算 `effective_status`，導致實際狀態停留在上次 LibreNMS
  重算結果（可能已過時好幾天）。現在只要代理當次掃到回應，便立即把該 IP 翻成
  `online (scanner)` / `online`，並記錄離線→上線的異動。

### 新增
- **安裝程式自動建立第一個 `admin` 帳號並產生隨機密碼**，於結束時印出一次（亦存到
  `/etc/jt-ipam/.admin-initial-password`，僅 root 可讀）。README 補上
  `create-admin --force-update` 重置密碼的 CLI 說明。
- **掃描代理安裝程式會一併安裝選用探測工具**（`nmap`、`samba-common-bin`、
  `avahi-utils`），讓 OS / NetBIOS / mDNS 探測開箱即用；可用
  `JT_IPAM_SKIP_PROBE_TOOLS=1` 略過。
- **不可用探測旁新增「安裝說明」彈出**（掃描代理頁與子網路編輯對話框），顯示解鎖該探測
  所需的套件 / 指令。

## [0.4.107] - 2026-06-07

### 新增
- **Wazuh / Proxmox VE / AdGuard / DNS 整合的限定子網路範圍**（migration 0072），比照
  LibreNMS：各整合可限定只在指定子網路內比對 IP，避免不相關系統的重疊網段把 hostname /
  OS 等資訊誤掛到別的 IP。留空＝全域比對。

### 變更
- 子網路編輯：所選掃描代理不支援的探測項目會反灰（與掃描代理頁一致）。
- NAT 表格：點規則列可開啟該筆細節（會略過 IP / 裝置連結）。
- 子網路列表：樹狀展開箭頭改放在 CIDR 欄，不再佔用釘選欄。

### 修正
- switch_port 提示改顯示 `裝置@連接埠` 格式（非 `裝置 / 連接埠`）。

## [0.4.106] - 2026-06-07

### 新增
- **OPNsense 防火牆關聯範圍**（migration 0071）：每台防火牆可依機房 / 單位 / 明確子網路 /
  介面→子網路對應設定範圍。同步進來的 NAT 規則只會在範圍內子網路配對 IP，多台防火牆共用
  同一 RFC1918 網段時不再誤掛到錯的 jt-ipam IP；未設定範圍者沿用原本全域 IP 字串比對。
- NAT 頁：滑過已關聯到 jt-ipam 的 IP 會即時彈出該 IP 細節（主機名稱 / 狀態 / MAC / 製造商 /
  子網路 / 單位 / 裝置 / 交換器位置…），懶載入；點擊進入該 IP 詳細資料頁。

### 變更
- 新增的子網段繼承父網段的單位；`rebuild_subnet_hierarchy` 會自動修補（多層串接）。
- 左側子網路樹：下層子網段改為真正可展開的巢狀節點＋連接線（取代「↳」首碼）；父節點標題仍可點進詳細資料。
- 左側選單版本號字體放大。

### 修正
- 淺色主題下含連結的 tooltip（如表格 ellipsis tooltip）綠字在深底看不清；連結改用 tooltip 淺色字。
- 防火牆關聯範圍表單的「單位 / 客戶」下拉顯示「無資料」（選項未載入）。

## [0.4.105] - 2026-06-07

### 修正
- 子網路存檔出現「Invalid request」：編輯表單會送 `master_subnet_id`，但 `SubnetUpdate`
  （嚴格 schema、禁止額外欄位）沒宣告它。已補上欄位，編輯子網路恢復正常。
- 子網路列表：點「展開下層」的箭頭會誤進入該子網路而非展開；已讓 row 點擊忽略展開鈕。

### 變更
- **統一子網路編輯**：子網路列表與子網路詳細資料頁改共用同一個 `SubnetEditModal` 元件，
  兩處編輯欄位完全一致（區段 / VLAN / VRF / 上層子網路 / 逐項掃描 / 掃描代理…），不再分歧。
- 左側選單：子網段依 `master_subnet_id` 巢狀排在父網段之後並以「↳」縮排（仍可點擊進入）。
- 頂列 RWD 美化：語言 / 佈景 / 帳號改 pill 按鈕含 hover、鈴鐺兩側分隔線、與搜尋框垂直置中；
  移除下拉小箭頭以省寬度。
- Graylog 教學：建議 Title / Description / Name（`jt_ipam_adapter` / `jt_ipam_cache` /
  `jt_ipam_table`）；HTTPS 與明文 HTTP(8088) 兩種網址；Line Separator `\n`、Ignore
  characters `#`、Refresh interval 300s、Expire after access 300s、Default single/multi
  value 留空；IP 欄位名輸入框即時改寫 pipeline rule 並做 Graylog 欄位名驗證；rule 名為
  `jt-ipam enrich <欄位> -> <欄位>_hostname`；pipeline `lookup_value()` 用對照表名稱；
  範例改用 `src_ip_hostname`。

## [0.4.104] - 2026-06-07

### 修正
- Graylog DSV 對照表端點改為每個 IP 只輸出一次。同一個 IP 可能存在於多個（重疊）
  子網路，原本會產生重複列，導致 Graylog「DSV File from HTTP」資料配接器報
  「Multiple entries with same key」。現已依 IP 去重（依排序取第一筆）。

## [0.4.103] - 2026-06-07

### 變更
- 頂列改為 RWD：螢幕較窄時，語言 / 佈景 / 帳號改為只顯示 icon（icon 觸發下拉）、
  搜尋框自動縮小，不再換行擠成多列。
- 新增子網路時，未指定單位則**自動繼承父網段的單位**，子網段會歸到側邊選單同一個
  單位群組下；新增 / 編輯 / 刪除後左側子網路樹立即刷新。
- IP 編輯視窗：OS 探測顯示與子網路 / 掃描代理設定相同的「侵入性」標籤 + 提示。

## [0.4.102] - 2026-06-07

### 變更
- 異常偵測（MAC 漂移）：「出現位置」的交換器改顯示友善名（LibreNMS sysname / hostname），
  不再顯示原始裝置 UUID；裝置 / 埠 / 最後出現三欄改為對齊網格呈現。

## [0.4.101] - 2026-06-06

### 變更
- 儀表板**區段熱度**卡片重新設計：熱度條改用「平均子網路使用率」（不再被單一大型稀疏網段
  稀釋成趨近 0%），並列出該區段子網路依使用率分布（滿載 / 偏高 / 中等 / 偏低）與
  子網路 / 已用摘要，資訊更充實。

### 修正
- 機櫃：最左機櫃的框線左邊被水平捲動容器裁掉；於兩側補小邊距使其完整顯示。
- 「OS 來源優先順序」區塊標題用詞。

## [0.4.100] - 2026-06-06

### 新增
- **OS 來源優先順序**（掃描代理 / LibreNMS / Wazuh）：在「名稱 / ARP 來源順序」頁可拖拉
  排序，決定多個來源都回報 OS 時以誰為準；IP 詳細資料的 OS 欄位會顯示解析出的來源。
- 機櫃：原「合併單卡」開關改為清楚的兩段式切換（獨立卡片 / 合併卡片）；合併卡片新增
  共用的正面 / 背面切換與匯出（合併裝置清單）。

### 變更
- 稽核轉送設定由「Graylog」改為通用的「Log 伺服器」（GELF / syslog 適用任何收集器）。
- IP 清單 OS 欄改為一行顯示（icon 永遠不縮、空間不足時 label 裁切）；主機名稱欄縮窄讓位。
- 掃描代理表格欄寬調整，使「最後回報」不再折行。
- switch_port 提示一律顯示完整 `裝置@連接埠` 全文（低信心時再附說明）。

## [0.4.99] - 2026-06-06

### 變更
- MCP 工具帶出新的掃描 / OS 欄位：`get_ip_detail` 回傳 OS 推測 / 家族 / 來源與排除的探測；
  `list_scan_agents` 回傳已啟用 / 可用探測與最後來源 IP。

## [0.4.98] - 2026-06-06

### 變更
- OS 偵測結果在 IP 詳細資料主要欄位表中以「**作業系統**」欄位呈現（上方），子網路 IP
  清單也新增可切換的 **OS** 欄。

## [0.4.97] - 2026-06-06

### 新增
- 掃描代理：新增「**立刻執行一次**」動作，代理下次 poll 時立即跑所有已啟用的探測
  （migration 0070）；OS 偵測（`nmap -O`）在裝有 nmap 的代理主機上端到端驗證可用
  （以 root 執行）。
- 探測間隔輸入框顯示單位（秒）與換算提示。

## [0.4.96] - 2026-06-06

### 變更
- 掃描代理的探測間隔輸入框加上單位後綴（秒）與換算提示（如 86400 → 「1 天」）。

## [0.4.95] - 2026-06-06

### 變更
- 掃描探測：移除連接埠探測選項（TCP 連接埠存活、連接埠 / 服務掃描）與 SNMP，
  因為 jt-ipam 不開放需要憑證或連接埠掃描類的探測。保留：ICMP / ARP / 反解 DNS /
  NetBIOS / mDNS / OS 偵測。
- 掃描代理：當代理回報的版本落後 server 內建的代理程式時，顯示「**可更新**」標籤
  （代理是從 jt-ipam server 自我更新，非 GitHub；此標籤用來凸顯自我更新失敗的代理）。
- 拓樸圖：子網路中心點分開時，VPN 對連的防火牆會保持靠近，不再被推到相對最遠的兩端。

> 英文版見 [CHANGELOG.md](CHANGELOG.md)。

## [0.4.94] - 2026-06-06

### 新增
- **可組態的掃描探測**，三層模型（migration 0069）：
  - **探測項目目錄**（icmp / tcp / arp / rdns / netbios / mdns / os / ports），
    每項分輕量 / 重量、各自預設間隔與侵入性；預設**只開 ICMP**。重項目（OS / 連接埠
    掃描）走**自己的長間隔**，絕不跟 ICMP 同頻。
  - **掃描代理**：勾選可執行的探測 + 各重項目間隔；代理會自我回報實際裝得起哪些
    （其餘反灰）。
  - **子網路**：選擇要跑的探測（`scan_method`）。
  - **IP 位址**：逐項略過探測（原「不掃 ping」一般化，icmp 保持同步）。IP 詳細資料頁
    顯示**實際生效**的探測集（子網路要跑 − IP 略過 ∩ 代理能力）。
- **OS 偵測顯示**：掃描結果正規化成 OS 家族（Windows / Linux / macOS / BSD /
  網路裝置 / 印表機 / 儲存 / 虛擬化…），並以每家族 SVG icon 呈現（IP 清單欄 +
  IP 詳細資料），tooltip 顯示原始字串。
- 代理 poll/report 協定帶上每子網路探測、各探測間隔、逐 IP 略過覆寫，以及更豐富的
  結果（rdns / os_guess / open_ports / probes_run）；內建代理新增 tcp/arp/rdns 探測
  與快 / 慢迴圈排程。

## [0.4.92] - 2026-06-06

### 新增
- 進階（租戶 / 電路 / 聯絡人）與電力頁：同頁多張表格改拆成**內層頁籤**（比照防火牆
  規則 / 別名的樣式）。進階 / 電力 / 虛擬化每張表格都改成**統一工具列**：
  篩選 + 重新整理 + 新增 + 欄位選擇 + 匯出。
- 機櫃：新增**合併單卡**檢視模式（同機房所有機櫃排在同一張卡）。
- IP 拓樸圖：**選取連線後維持高亮**，並以卡片顯示兩端（IP / 裝置 / 連接埠，單邊
  已知也顯示）；多個子網路中心點分散，雙網段裝置不再擠在一起。
- 電路：**固定 IP 欄位**（IP / 閘道 / 遮罩 / DNS）+ 關聯裝置（migration 0067）；
  內建**電路類型**並可新增 / 刪除管理。
- 掃描代理：顯示**最近來源 IP**（migration 0068）。
- 裝置詳細資料：IP 清單新增一鍵「**新增 IP 對應**」按鈕。
- Graylog DSV 設定獨立成「**整合 Graylog**」頁面（放在整合 Wazuh 下），附串接教學。

### 變更
- nginx API 限流上調（100 → 1200 r/m、burst 20 → 80），解決 API 密集頁面偶發的
  「連線失敗」。
- IP 位址編輯：儲存鈕改綠色；存檔 / 取消後回到該 IP 詳細資料頁。

### 修正
- **舊 bundle 換頁卡住**：換頁載入分割 chunk 失敗時，路由會自動重載一次；建置改為
  **跨版本保留 hash 資產**（清理 7 天前的舊檔），讓部署前開著的分頁換頁時不再
  抓不到 chunk（404）而卡住。
- 聯絡群組表格誤用租戶群組欄位（打到錯的 API）：已用專屬欄位修正。
- ruff：修正 `audit.py` 的 noqa 規則碼、`sso.py` 的 import 排序。

### 安全 / 雜項
- **vitest** 開發相依升級 3.2.6 → 4.1.8（修補「Vitest UI server 任意檔讀取 / 執行」
  critical 通報；僅開發用，不在正式 bundle 內）。
- 新增雙語文件：`CHANGELOG_zh-TW.md`、`SECURITY_zh-TW.md`，以及英文
  `TEST_CHECKLIST.md`（搭配 `TEST_CHECKLIST_zh-TW.md`）。
- `scripts/*.sh` 全面英文化（註解與訊息）；行為不變。

## [0.4.79] - 2026-06-06

### 新增
- **SSO 網頁設定**：OIDC 與 SAML 改為 DB 化並提供管理員網頁設定（env 預設 + DB
  覆寫，secret 以 AES-GCM 加密）；新增 LDAP 管理頁。
- **裝置電源埠 ↔ PDU 插座**建模（NetBox PowerPort 風，migration 0066）。
- **版本自動重載**：輪詢 `dist/version.json`，部署新版時提示重新整理（這是「存檔
  沒生效」舊 bundle 問題的根因）。
- **完整雙語文件**：README 與所有 `docs/*.md` 提供中英版本；GitHub Pages 功能地圖
  樹狀頁。

### 變更
- 全站通用表格**欄位選擇 + 多格式匯出**（含零相依 `.ods` / `.odt`、`.xlsx`、PDF）。
- 通用釘選改存後端偏好（migration 0065）；機櫃正面 / 背面安裝面支援。

## [0.4.61] - 2026-06-05

### 新增
- **全域基礎設施資料的 RBAC 收斂**：`require_global_read` / `has_global_read` /
  `can_edit`。列表、詳細資料、搜尋、儀表板彙總、計數與趨勢全部依使用者可見範圍縮放；
  操作按鈕依能力反灰。
- **纜線追蹤**（NetBox 風多跳，migration 0063）：新增 `device_ports` 表，支援
  bridge → NIC → 外部裝置穿透。
- 機櫃**半 U** 支援與正 / 背面視覺化；裝置詳細資料的機櫃圖標示本裝置位置。

### 變更
- AI / MCP：100 題實測修一輪；工具清單依權限過濾；任何異動前加**確認 gate**；
  大量結果支援 cursor 分頁與「下一批」續抓。
- 歸檔的子網路連帶隱藏其 IP（清單 + 搜尋）。

### 修正
- 修補 AI 對話 / 拓樸圖的 **RBAC 繞過**（零權限帳號原本可問到 IP / 裝置、看得到
  拓樸）。

## [0.4.43] - 2026-06-04

### 新增
- **裝置間纜線 / 連接埠**連線管理；佈線與電力資源支援完整 CRUD 編輯。
- LDAP 管理頁；AI 異動確認 gate；Graylog DSV 查表（埠 8088 明文 HTTP）。
- 儀表板圖表；裝置詳細資料顯示所在機櫃圖。

### 變更
- Proxmox 連線設定移到管理區；撈取節點網路介面（bridge / bond / NIC）並可追蹤。

### 修正
- 主機名稱同步反覆抖動；左半 U 放入裝置存檔 500；稽核 `object_id` 必須是 UUID
  （`append_audit` 要帶 `request_id`）。

## [0.4.32] - 2026-06-02

### 新增
- 裝置安裝方向（migration 0057）：裝置可標記安裝於**機櫃正面或背面**；移除機櫃
  呈現面欄位。
- 版本資訊管理頁：顯示目前版本 + Python 與主要後端套件版本，並可一鍵檢查 GitHub
  最新版。
- 地點清單顯示**機櫃數 / 裝置數**欄；子網路清單顯示**釘選**欄並可一鍵切換。
- IP 位址編輯器提供一鍵**關聯相符裝置**（與裝置→IP 關聯鈕互為鏡像）。
- 機櫃表單常見寬 / 深**快選標籤**；進機櫃頁自動選取已釘選的地點。
- 遠端分頁清單（IP 位址 / 稽核 / 使用者 / 裝置）的匯出可抓**完整資料集**（非僅
  當前頁）。
- GitHub Actions CI 實際執行並把關：前端（eslint flat config / vue-tsc / vitest /
  build）與後端（alembic / pytest / bandit / gitleaks）。
- 裝置 ↔ IP 關聯：裝置清單推導有效管理 IP（primary_ip → LibreNMS 管理 IP →
  名稱即 IP），有相符 IP 物件時 render 成可點連結，未掛上時提供一鍵「關聯」鈕；
  IP 編輯器可挑裝置，`/devices/{id}/relations` 提供關係鏈。
- 掃描代理自動探索：代理對其負責且開啟掃描的子網路內未知 IP 推送時，自動建立 IP
  物件（自帶說明，非抄 phpIPAM）；重疊網段僅在代理自己的子網路內以最長首碼比對。
- 各來源優先序拆成獨立卡片：主機名稱、裝置名稱、ARP/MAC，以及新的**裝置型號**
  優先序（各卡中手動最高且不可關閉）。
- IP 搜尋新增**完全相符**切換（IP / 主機名稱須等於關鍵字，`198.51.100.1` 不再也
  比對到 `198.51.100.1xx`）。
- 子網路可透過 `allow_overlap` 明確**允許重疊**（如不同租戶 / 地點下的同一 CIDR）。
- OPNsense 別名同步：別名拉進 `opnsense_synced_aliases`。
- 儀表板：釘選地點 / 釘選機櫃卡片；機櫃頁可用迷你機櫃挑選器把裝置放入空 U 位。
- GitHub Pages 站：專案 logo + favicon、內嵌 SVG 圖示（無 emoji）、修正定位
  （非「建構於 phpIPAM 之上」）。

### 變更
- 來自 LibreNMS 的裝置命名改優先 **sysName** 而非 hostname（常只是 IP）；裝置名稱
  優先序預設順序對應調整，型號由 LibreNMS 硬體資訊回填。
- DNS 同步對每個 IP 套用一個決定性主機名稱（排序後），修正 IP 有多筆 A 記錄時的
  名稱抖動。
- 主機名稱優先序納入 Wazuh 與 AdGuard 來源（原本有觀測到卻沒列在優先序 UI）。
- 平面圖機櫃可旋轉**任意角度**（軟貼齊正交），不限 0/90/180/270；佔地依實際寬 / 深
  縮放。
- VPN 隧道配對依方法標示（migration 0058）：WireGuard 公鑰（可靠）vs IPsec 端點
  比對（盡力）；IPsec 比對也對應各防火牆自身隧道本地端點以提高命中率。
- 全站文案從「新世代」改為「可自架、以整合為核心」（Pages / README / SPEC / app）；
  Pages 強調開源整合 + phpIPAM 匯入、加上強調色、拆分安裝 / 升級 / 解除安裝。

### 安全
- OPNsense config.xml 改用 **defusedxml** 解析（XXE）；子網路重疊 / master SQL 全
  參數化；bandit 在 medium+ 嚴重度下乾淨。

### 修正
- 子網路釘選重整後不一致：改為切換時同步持久化，而非靠元件層 watcher。
- GeoIP 資料庫下載改回 legacy `geoip_download` 端點（新 permalink 會 302 到 S3 並
  拒絕轉發的授權標頭）。
- 平面圖上傳 500（uploads 目錄擁有者）；稽核記錄文件表格列因未跳脫 SQL `||` 損壞。

### 測試
- 新增回歸覆蓋：型號優先序、子網路重疊、完全相符 IP 搜尋、掃描自動探索、主機名稱
  來源清除、主機名稱順序完整性、裝置 IP 比對旗標、裝置 / IP 關係鏈、OPNsense 別名
  解析 + 同步、LibreNMS 裝置連結、DNS 拉取命名、Wazuh/Proxmox 同步、IPsec 配對、
  版本端點、機櫃面 / 地點計數，以及前端 usePinned 單元測試。

## [0.4.31] - 2026-06-01

### 新增
- NAT / 電路欄位擴充（migration 0053）：NAT 補齊完整 OPNsense 規則集（停用 /
  no-RDR / IP 版本 / 來源·目的反向 / 埠範圍 / 記錄 / 分類 / NAT reflection / pool /
  filter-rule / 別名參照）；電路新增上 / 下行頻寬。OPNsense 同步會填入。
- 裝置詳細資料：Wazuh 代理 + Proxmox VM 面板（依 IP 比對）；編輯鈕。
- 工具：DNS / 郵件診斷（MX/SPF/DKIM/DMARC）+ 機房電力試算。
- 機櫃圖 → 可用 draw.io 編輯的 SVG 匯出；機房釘選；清單頁快速篩選；使用者選單內
  自己的 AI 對話歷程；權限總覽。
- 拓樸圖：縮放 / 適配按鈕、可點圖例切換、預設顯示釘選子網路。

### 變更
- 機房 = 地點（選單改標「機房 / 地點」）；站對站 VPN；NAT 別名參照可點到防火牆頁。
- VPN WireGuard 配對交叉填入兩端真實 WAN IP（原本顯示 LAN）。
- 平面圖：固定大小控制點、0/90/180/270 旋轉貼齊、工具列移到畫布下方。
- 全站卡片標題色帶 + 深色模式表格 / 卡片層次。

### 修正
- 拓樸圖子網路篩選漏掉以名稱 / ARP 推導的裝置。
- 多處 i18n / 用詞 / 按鈕高度修正（協定、配電盤 / 饋線 / 插座、通知…）。

## [0.4.30] - 2026-06-01

### 新增
- 管理表格的匯出（CSV / Markdown / PDF / ODS / ODT）：使用者、稽核、DNS、LibreNMS、
  Wazuh（執行個體 / 代理 / 失聯）、防火牆（防火牆 / 對應 / 規則）與掃描代理。

### 變更
- 全域**地圖供應商**選擇從地點頁移到 **設定 → 系統**（僅管理員）。新增非管理員的
  `GET /system/map-provider` 讓地點地圖預覽對所有人可 render，`PUT` 仍限管理員。

### 修正
- 資料表標頭不再換行：全域規則讓短的 CJK 標題（如 子網路）不受排序箭頭間距影響
  維持單行。

## [0.4.x] - 2026-05/06

### 新增
- **物件層級 RBAC**，涵蓋 7 種物件（客戶 / 區段 / 子網路 / IP / 裝置 / 機櫃 /
  地點），含階層繼承、各類型「全部」萬用，與 5 個內建角色（系統管理員、唯讀檢視者、
  網路操作員、稽核員、部門管理員）。可見性套用於列表端點、全域搜尋、拓樸圖與所有
  選擇器。
- **權限管理 UI**：主體（使用者 / 群組）挑選器、授權表，與「全部」/ 特定多選 +
  讀 / 寫 / 管理層級的授權流程。
- **MCP 伺服器**：擴充工具集，支援 stdio 與 Streamable HTTP；掛在 `/api/mcp`，可
  透過 nginx 反代連到。寫入工具自我限管理員。
- **客戶**（管理單位）掛到區段 / 子網路 / 裝置 / IP，以及 IEEE **OUI 廠商**表與
  月排程更新。
- **AI 對話**改進：歷程持久化、每則時間戳、模型與耗時顯示、模型參數 tooltip
  （家族 / 參數量 / 量化 / 上下文長度，經 Ollama `/api/show`）。
- **全域搜尋**擴及 VPN、客戶、機櫃、地點、NAT、DNS 記錄、防火牆與 IP 申請：全部
  經 RBAC 過濾。
- 寬表格的浮動黏附水平捲軸；精緻淺 / 深主題；佈線 / 電力 / VPN 拆成三個獨立頁面。

### 變更
- 正式資料庫由 `SQL_ASCII` 轉 `UTF8`。
- 台灣用語修正（如 首碼 取代 前綴）。

### 修正
- 多項 QA 驅動的 UI 修正（欄寬、儀表板小工具樣式、淺色模式文字選取對比、拓樸節點
  詳細資料 popover、tooltip 裁切）。

## [0.3] - Phase 1–3 baseline

- phpIPAM 對等（區段 / 子網路 / IP / VLAN / VRF / NAT / 裝置 / 機櫃 / 地點 /
  IP 申請）、TOTP + API token、強制 TLS。
- 多廠牌 DNS、深度 LibreNMS 整合、異常偵測、SHA-256 稽核鏈、pgvector 語意搜尋。
- 租戶 / 佈線 / 電力 / VPN / 虛擬化、Proxmox 同步、Cytoscape 拓樸、OIDC/SAML SSO、
  OPNsense 防火牆同步、Wazuh 代理盤點。

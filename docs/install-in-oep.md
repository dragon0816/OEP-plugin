# Installing a packed plugin in OEP / 在 OEP 安裝測試

## 繁體中文

請在測試用的 OEP 環境操作，並只用虛構資料。

1. 在本專案打包：`npm run oep-plugin -- pack plugins/<名稱>`。記下畫面上的檔案路徑和 SHA-256 檔案指紋。
2. 開啟 OEP，進入「能力 → 外掛」，選擇剛才的 `.oepplugin` 檔案。
3. 核對預覽畫面：發行者、版本、申請的權限、事件清單和 SHA-256 是否與打包結果相同。預覽 5 分鐘後失效。若 OEP 版本不在外掛的 `oepCompatibility` 範圍內，會再多一次確認；請改用測試過的版本範圍重新打包，而不是直接略過。
4. 確認安裝。OEP 會記住這個檔案指紋；之後檔案內容被換掉時，外掛會自動停用。
5. 到「主功能 → 外掛」開啟外掛頁，按下按鈕，確認出現「工作程序已完成」。切換英文介面再試一次。
6. 有宣告事件的外掛，到「事件信箱」查看並標示為已處理。知識外掛則開啟審核連結，核准或退回。
7. 更新外掛：提高 `version` 後重新打包並安裝。OEP 會標示新增的權限。若要退回舊版，使用外掛的回復（rollback）功能；回復會選回上一個已驗證的版本並保留資料。

## English

Use a disposable OEP test profile and synthetic data only.

1. `npm run oep-plugin -- pack plugins/<name>`. Note the output path and SHA-256.
2. In OEP open **Capabilities → Plugins** and choose the `.oepplugin` file.
3. Check the preview: publisher, version, permissions, events and the SHA-256. The preview expires after five minutes. If your OEP release is outside the plugin's `oepCompatibility`, OEP asks for a separate confirmation; rebuild with a tested range instead.
4. Confirm. OEP records the archive digest and disables the plugin if the installed bytes change later.
5. Open the page under **Main features → Plugins**, run the action and wait for the completed state. Switch the language and repeat.
6. For a plugin with events, open the **Event mailbox** and mark the event handled. For a knowledge plugin, open the review link and approve or reject.
7. To update, raise `version`, pack and install again. OEP marks added permissions. Rollback selects the previous verified package and keeps stored data.

Developers who run OEP from source can install the same file in a test instance started with an isolated data directory (`OEP_DATA_DIR` set to an absolute disposable path). Never point tests at a daily-use OEP profile.

The developer Skill can also be installed in OEP: `npm run skill:pack`, then **Capabilities → Skill → Install Skill from ZIP** with `dist/skills/oep-plugin-developer.zip`, and enable it for an assistant.

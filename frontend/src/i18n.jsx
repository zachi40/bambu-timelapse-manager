import { createContext, useContext, useEffect, useMemo, useState } from 'react';

// All the texts of the UI, in English and Hebrew. {name} parts are filled in by t().
const TEXTS = {
  en: {
    appName: 'Timelapse Manager',
    library: 'Library', printers: 'Printers', activity: 'Activity', settings: 'Settings',
    language: 'Language', lightMode: 'Switch to light mode', darkMode: 'Switch to dark mode',
    logout: 'Log out', loading: 'Loading...', save: 'Save', cancel: 'Cancel', close: 'Close',
    edit: 'Edit', remove: 'Remove', back: 'Back', next: 'Continue', retry: 'Try again',
    serverDown: 'The server of the app does not answer.',
    watchingN: 'Watching {n} printers', watching1: 'Watching 1 printer', noPrinters: 'No printers yet',
    isPrinting: '{name} is printing, {percent}%',
    connectedN: '{n} of {total} connected',

    // login
    loginTitle: 'Log in', username: 'User name', password: 'Password', loginButton: 'Log in',

    // setup
    setupTitle: 'First-time setup',
    stepAccount: 'Account', stepAccountHint: 'Admin user name and password',
    stepPrinters: 'Printers', stepPrintersHint: 'Add each printer and test the connection',
    stepRules: 'Saving options', stepRulesHint: 'Which prints to save and where',
    stepFinish: 'Finish', stepFinishHint: 'Review and start watching',
    stepOf: 'Step {n} of {total}',
    accountTitle: 'Create the admin account',
    accountText: 'You will use this user name and password to open the app.',
    passwordAgain: 'Password again', passwordShort: 'The password needs at least 8 characters.',
    passwordMismatch: 'The two passwords are not the same.',
    printersTitle: 'Add your printers',
    printersText: 'The IP address and access code are on the printer screen, under Settings. The serial number is found automatically.',
    fromConfig: 'From your existing config.json',
    printerName: 'Name', printerNamePlaceholder: 'For example: printer in the backyard',
    ipAddress: 'IP address', accessCode: 'Access code', accessCodeKeep: 'Leave empty to keep the saved code',
    addToList: 'Add to the list', test: 'Test', testing: 'Testing...', testAll: 'Test connection',
    addedPrinters: 'Added printers', noPrintersAdded: 'No printers added yet. You can also add them later.',
    rulesTitle: 'Saving options', rulesText: 'You can change all of these later in Settings.',
    storageTitle: 'Storage',
    storageText: 'Videos are saved in {dir}, one folder per printer. The database is built in, there is nothing to install.',
    finishTitle: 'Ready to start',
    finishText: 'The app will connect to your printers and save the timelapse each time a print ends.',
    summaryUser: 'Admin user', summaryPrinters: 'Printers', summarySaving: 'Saved prints',
    summaryOnPrinter: 'After saving', startWatching: 'Finish and start watching',
    onlyCompleted: 'Completed prints only', allEvents: 'Completed, failed and cancelled prints',
    keepOnPrinter: 'The video stays on the printer', deleteOnPrinter: 'The video is deleted from the printer',

    // probe results
    statusOk: 'Status: connected', statusFail: 'Status: no connection',
    filesOk: 'Files: {n} videos on the printer', filesFail: 'Files: no answer',
    filesUsb: 'USB storage: {n} videos', filesInternal: 'Internal storage: {n} videos',
    filesFailHelp: 'The file service of this printer does not answer, so the app cannot download its videos. Restart the printer, then test again.',
    timelapseOff: 'Timelapse is switched off on this printer right now. A new print makes a video only if timelapse is turned on when the print starts. Videos that are already on the printer are not affected.',

    // library
    videosCount: '{shown} of {total} videos', modelName: 'Model name', searchPlaceholder: 'Search, for example: dreidel',
    printer: 'Printer', allPrinters: 'All printers', from: 'From', to: 'To',
    result: 'Result', allResults: 'All results', sortBy: 'Sort by',
    completed: 'Completed', failed: 'Failed', cancelled: 'Cancelled', imported: 'Imported',
    sortNewest: 'Newest first', sortOldest: 'Oldest first', sortLargest: 'Largest first', sortName: 'Model name',
    clearFilters: 'Clear filters', selectedInfo: '{n} selected, {size}',
    downloadSelected: 'Download selected', downloadAll: 'Download all {n} as ZIP', clearSelection: 'Clear selection',
    select: 'Select {name}', deselect: 'Remove {name} from the selection', download: 'Download', play: 'Play {name}',
    deleteVideo: 'Delete', deleteVideoConfirm: 'Delete this video from the library? The file is removed from the disk.',
    deleteSelected: 'Delete selected', deleteSelectedConfirm: 'Delete {n} videos from the library? The files are removed from the disk.',
    loadMore: 'Show more', emptyLibrary: 'No videos yet',
    emptyLibraryText: 'When a print completes, its timelapse is saved here. You can also import the videos that are already on a printer, from the Printers page.',
    emptyFiltered: 'No videos match these filters',

    // printers
    printersCount: '{n} printers', addPrinter: 'Add printer', testAndAdd: 'Test and add', addAnyway: 'Add anyway',
    editPrinter: 'Edit printer', removePrinterConfirm: 'Remove the printer "{name}"? Its saved videos are kept.',
    statePrinting: 'Printing', statePaused: 'Paused', stateIdle: 'Idle', stateOffline: 'Offline',
    percentLeft: '{percent}%, {minutes} min left', willSave: 'The timelapse will be saved when this print completes.',
    willNotSave: 'This print makes no timelapse: it is turned off on the printer.',
    statusConnection: 'Status connection', fileAccess: 'File access', timelapseOnPrinter: 'Timelapse on the printer',
    videos: 'Videos', connected: 'Connected', notConnected: 'Not connected', working: 'Working', noAnswer: 'No answer',
    checking: 'Checking...', on: 'On', off: 'Off', unknown: 'Unknown', backupChannel: 'Backup channel',
    filesBackupHelp: 'The normal file service (FTP) of this printer does not answer, so the app uses the backup channel (port 6000). Videos are still saved. Restarting the printer usually brings FTP back.',
    savedAndOnPrinter: '{saved} saved, {remote} on the printer', savedOnly: '{saved} saved',
    savedUsbInternal: '{saved} saved. On the printer: {remote} on USB, {internal} on internal storage',
    importOld: 'Import the {n} videos on the printer', importing: 'Importing...',
    importConfirm: 'Copy all {n} videos from the printer into the library? This can take a while. Videos that are already here are skipped.',
    importConfirmDelete: 'Warning: the option "delete from the printer" is on, so the videos will be removed from the printer after they are copied.',
    noPrintersTitle: 'No printers yet', noPrintersText: 'Add a printer to start saving its timelapse videos.',

    // activity
    activityTitle: 'Activity', onlyProblems: 'Only warnings and errors', searchLog: 'Search the log',
    time: 'Time', level: 'Level', message: 'Message', info: 'Info', warning: 'Warning', error: 'Error',
    general: 'General', noActivity: 'Nothing has happened yet.', currentOptions: 'Current options',
    changeOptions: 'Change options', optConvertOn: 'Videos are converted', optConvertOff: 'Original files are kept',

    // settings
    watchOptions: 'Watch options', watchOptionsText: 'These are the same options as the flags of the command-line tool.',
    optSaveAll: 'Also save failed and cancelled prints', optSaveAllHint: 'Off: only completed prints are saved.',
    optDelete: 'Delete the video from the printer after it is saved', optDeleteHint: 'Off: the video stays on the printer too.',
    optConvert: 'Convert the video with ffmpeg', optConvertHint: 'Off: the file is kept exactly as the printer made it (recommended for printers that make .mp4).',
    optGpu: 'Use an NVIDIA GPU for the conversion', optGpuHint: 'Off: the conversion runs on the CPU.',
    optUpscale: 'Scale the video to 1920x1080', optSpeed: 'Frame-rate factor',
    optSpeedHint: '1 keeps all frames. 0.3 keeps 30% of the frames, which makes the video less smooth.',
    telegram: 'Telegram', telegramText: 'Send each saved video to a Telegram channel (files up to 49 MB). Leave empty to turn off.',
    botToken: 'Bot token', channelId: 'Channel or chat ID',
    checkConnection: 'Check connection', removeToken: 'Remove the token',
    tokenSaved: 'A token is saved and hidden. Type a new one only to replace it.',
    telegramBotOk: 'The token works: the bot is @{bot}.',
    telegramChatOk: 'The bot can reach "{chat}".',
    telegramNoChat: 'Add a channel or chat ID to check that too.',
    telegramError_invalid_token: 'Telegram does not accept this token. Copy it again from @BotFather.',
    telegramError_chat_not_found: 'But the bot cannot reach this channel or chat. Check the ID, and that the bot was added to the channel (as an admin) or the group.',
    telegramError_network: 'Could not reach Telegram. Check the internet connection of this computer.',
    optKeep: 'Keep the video in the library after it was sent', optKeepHint: 'Off: the file is deleted after a successful upload.',
    saveOptions: 'Save options', saved: 'Saved',
    appearance: 'Appearance', theme: 'Theme', themeLight: 'Light', themeDark: 'Dark', themeSystem: 'Same as the device',
    account: 'Account', loggedInAs: 'Logged in as {name}', changePassword: 'Change password',
    currentPassword: 'Current password', newPassword: 'New password', passwordChanged: 'The password was changed.',
    libraryFolder: 'Library folder', libraryFolderText: 'Videos are saved in {dir}.',
    rescan: 'Scan the folder again', rescanDone: 'The library matches the folder now.',
    flag: 'Flag',
    restartHint: 'If it still does not work, restart the printer and test again.',

    // API access
    apiAccess: 'API access',
    apiAccessText: 'Create a token so other apps and tools can read the library and download videos over HTTP, without a browser login. Send it in the header Authorization: Bearer <token>. There is also an MCP server for AI agents — see the README.',
    tokenNameLabel: 'What is this token for?',
    tokenNamePlaceholder: 'For example: NAS backup script',
    createToken: 'Create token',
    noTokens: 'No tokens yet.',
    tokenCreated: 'Token created',
    tokenCreatedText: 'Copy it now — it is shown only this once. If you lose it, revoke it and create a new one.',
    copy: 'Copy', copied: 'Copied', copyFailed: 'Could not copy automatically — select the token and copy it manually.',
    revoke: 'Revoke', revokeConfirm: 'Revoke this token? Any app using it will stop working.',
    tokenCreatedAt: 'Created {date}',
    tokenLastUsed: 'Last used {date}', tokenNeverUsed: 'Not used yet',

    // notification channels
    channels: 'Notification channels',
    channelsText: 'Send print events to email, Telegram, WhatsApp or a webhook. Add as many as you like and choose which events each one receives.',
    addChannel: 'Add channel', editChannel: 'Edit channel',
    noChannels: 'No channels yet. Add one to get notified when a print ends.',
    selectType: 'Choose a type',
    channelName: 'Name', enabled: 'Enabled',
    sendEvents: 'Send these events',
    evCompleted: 'Completed prints', evFailed: 'Failed or cancelled prints',
    evAlert: 'Problems (file access, import errors)', evImport: 'Import finished',
    noEventsChosen: 'No events chosen',
    includeVideo: 'Attach the timelapse video',
    includeVideoHint: 'Telegram uploads the file; email attaches it if small enough. WhatsApp and webhooks stay text only.',
    videoBadge: 'with video',
    typeEmail: 'Email', typeTelegram: 'Telegram', typeWhatsapp: 'WhatsApp', typeWebhook: 'Webhook',
    testChannel: 'Send test',
    testOk: 'Test message sent.', testFailed: 'Test failed: {error}',
    saveChannel: 'Save channel', removeChannelConfirm: 'Remove this channel?',
    secretSaved: 'Saved — leave empty to keep it',
    smtpHost: 'SMTP host', smtpPort: 'Port', smtpSecurity: 'Security',
    smtpUser: 'User name', smtpPassword: 'Password',
    mailFrom: 'From address', mailTo: 'To address(es)', mailToHint: 'Several, separated by commas',
    secStarttls: 'STARTTLS (587)', secSsl: 'SSL (465)', secNone: 'None',
    waToken: 'Access token', waPhoneId: 'Phone number ID', waTo: 'Recipient number',
    waToHint: 'In international format, e.g. 15551234567',
    waNote: 'The WhatsApp Cloud API sends text only, and may need an approved message template to reach you outside a 24-hour window.',
    webhookUrl: 'URL', webhookMethod: 'Method', webhookHeaders: 'Custom headers',
    headerName: 'Header', headerValue: 'Value', addHeader: 'Add header',

    // notifications
    notifications: 'Notifications', notificationsUnread: 'Notifications, {n} new', clearAll: 'Clear all',
    noNotifications: 'No notifications yet.',
    notificationsText: 'The bell at the top shows what happened: a timelapse was saved, a print failed, or a printer has a problem.',
    desktopNotifications: 'Also show notifications on this computer',
    desktopNotificationsHint: 'Works in this browser while the app is open in a tab.',
    desktopUnsupported: 'Notifications on the computer work only when the app is opened as http://localhost or over https.',
    desktopBlocked: 'The browser blocked notifications for this page. Allow them in the browser settings for this site, then turn this on again.',
    notifVideoSaved: 'Timelapse saved: {name} ({result})',
    notifPrintEnded: '{result}: {name}. The timelapse was not saved, because only completed prints are saved.',
    notifVideoMissing: 'No timelapse was saved for {name}. Open Activity to see why.',
    notifFileAccessFailed: 'The file service of this printer does not answer. Try restarting the printer.',
    notifFileAccessRestored: 'File access to this printer works again.',
    notifFileAccessBackup: 'The FTP file service of this printer does not answer. The app is using the backup channel, so videos are still saved.',
    notifImportFinished: 'Import finished: {count} new videos.',
    notifImportFailed: 'The import stopped early ({count} new videos). Open Activity to see why.',
  },
  he: {
    appName: 'מנהל טיימלפס',
    library: 'ספרייה', printers: 'מדפסות', activity: 'פעילות', settings: 'הגדרות',
    language: 'שפה', lightMode: 'מעבר למצב בהיר', darkMode: 'מעבר למצב כהה',
    logout: 'התנתקות', loading: 'טוען...', save: 'שמירה', cancel: 'ביטול', close: 'סגירה',
    edit: 'עריכה', remove: 'הסרה', back: 'חזרה', next: 'המשך', retry: 'נסו שוב',
    serverDown: 'השרת של האפליקציה לא עונה.',
    watchingN: 'במעקב אחרי {n} מדפסות', watching1: 'במעקב אחרי מדפסת אחת', noPrinters: 'אין עדיין מדפסות',
    isPrinting: '{name} מדפיסה, {percent}%',
    connectedN: '{n} מתוך {total} מחוברות',

    loginTitle: 'כניסה', username: 'שם משתמש', password: 'סיסמה', loginButton: 'כניסה',

    setupTitle: 'הגדרה ראשונית',
    stepAccount: 'חשבון', stepAccountHint: 'שם משתמש וסיסמה למנהל',
    stepPrinters: 'מדפסות', stepPrintersHint: 'הוסיפו כל מדפסת ובדקו את החיבור',
    stepRules: 'אפשרויות שמירה', stepRulesHint: 'אילו הדפסות לשמור ואיפה',
    stepFinish: 'סיום', stepFinishHint: 'בדיקה אחרונה והתחלת מעקב',
    stepOf: 'שלב {n} מתוך {total}',
    accountTitle: 'יצירת חשבון מנהל',
    accountText: 'עם שם המשתמש והסיסמה האלה תיכנסו לאפליקציה.',
    passwordAgain: 'סיסמה שוב', passwordShort: 'הסיסמה צריכה לפחות 8 תווים.',
    passwordMismatch: 'שתי הסיסמאות לא זהות.',
    printersTitle: 'הוספת המדפסות',
    printersText: 'כתובת ה-IP וקוד הגישה מופיעים במסך המדפסת, תחת הגדרות. המספר הסידורי מזוהה אוטומטית.',
    fromConfig: 'מתוך קובץ config.json הקיים',
    printerName: 'שם', printerNamePlaceholder: 'לדוגמה: המדפסת בחצר',
    ipAddress: 'כתובת IP', accessCode: 'קוד גישה', accessCodeKeep: 'השאירו ריק כדי לשמור על הקוד הקיים',
    addToList: 'הוספה לרשימה', test: 'בדיקה', testing: 'בודק...', testAll: 'בדיקת חיבור',
    addedPrinters: 'מדפסות שנוספו', noPrintersAdded: 'עוד לא נוספו מדפסות. אפשר להוסיף גם אחר כך.',
    rulesTitle: 'אפשרויות שמירה', rulesText: 'אפשר לשנות את כל אלה אחר כך בהגדרות.',
    storageTitle: 'אחסון',
    storageText: 'הסרטונים נשמרים ב-{dir}, תיקייה לכל מדפסת. מסד הנתונים מובנה, אין מה להתקין.',
    finishTitle: 'מוכנים להתחיל',
    finishText: 'האפליקציה תתחבר למדפסות ותשמור את הטיימלפס בכל פעם שהדפסה מסתיימת.',
    summaryUser: 'משתמש מנהל', summaryPrinters: 'מדפסות', summarySaving: 'הדפסות שנשמרות',
    summaryOnPrinter: 'אחרי השמירה', startWatching: 'סיום והתחלת מעקב',
    onlyCompleted: 'רק הדפסות שהושלמו', allEvents: 'הדפסות שהושלמו, נכשלו ובוטלו',
    keepOnPrinter: 'הסרטון נשאר במדפסת', deleteOnPrinter: 'הסרטון נמחק מהמדפסת',

    statusOk: 'סטטוס: מחובר', statusFail: 'סטטוס: אין חיבור',
    filesOk: 'קבצים: {n} סרטונים במדפסת', filesFail: 'קבצים: אין תשובה',
    filesUsb: 'אחסון USB: {n} סרטונים', filesInternal: 'אחסון פנימי: {n} סרטונים',
    filesFailHelp: 'שירות הקבצים של המדפסת הזו לא עונה, ולכן האפליקציה לא יכולה להוריד את הסרטונים שלה. הפעילו את המדפסת מחדש ובדקו שוב.',
    timelapseOff: 'הטיימלפס כבוי כרגע במדפסת הזו. הדפסה חדשה יוצרת סרטון רק אם הטיימלפס מופעל כשההדפסה מתחילה. סרטונים שכבר נמצאים במדפסת לא מושפעים.',

    videosCount: '{shown} מתוך {total} סרטונים', modelName: 'שם המודל', searchPlaceholder: 'חיפוש, לדוגמה: סביבון',
    printer: 'מדפסת', allPrinters: 'כל המדפסות', from: 'מתאריך', to: 'עד תאריך',
    result: 'תוצאה', allResults: 'כל התוצאות', sortBy: 'מיון',
    completed: 'הושלמה', failed: 'נכשלה', cancelled: 'בוטלה', imported: 'יובא',
    sortNewest: 'מהחדש לישן', sortOldest: 'מהישן לחדש', sortLargest: 'מהגדול לקטן', sortName: 'שם המודל',
    clearFilters: 'ניקוי סינון', selectedInfo: '{n} נבחרו, {size}',
    downloadSelected: 'הורדת הנבחרים', downloadAll: 'הורדת כל ה-{n} כקובץ ZIP', clearSelection: 'ביטול הבחירה',
    select: 'בחירת {name}', deselect: 'הסרת {name} מהבחירה', download: 'הורדה', play: 'ניגון {name}',
    deleteVideo: 'מחיקה', deleteVideoConfirm: 'למחוק את הסרטון מהספרייה? הקובץ יימחק מהדיסק.',
    deleteSelected: 'מחיקת הנבחרים', deleteSelectedConfirm: 'למחוק {n} סרטונים מהספרייה? הקבצים יימחקו מהדיסק.',
    loadMore: 'הצגת עוד', emptyLibrary: 'אין עדיין סרטונים',
    emptyLibraryText: 'כשהדפסה מסתיימת, הטיימלפס שלה נשמר כאן. אפשר גם לייבא את הסרטונים שכבר נמצאים במדפסת, מעמוד המדפסות.',
    emptyFiltered: 'אין סרטונים שמתאימים לסינון',

    printersCount: '{n} מדפסות', addPrinter: 'הוספת מדפסת', testAndAdd: 'בדיקה והוספה', addAnyway: 'הוספה בכל זאת',
    editPrinter: 'עריכת מדפסת', removePrinterConfirm: 'להסיר את המדפסת "{name}"? הסרטונים השמורים שלה יישארו.',
    statePrinting: 'מדפיסה', statePaused: 'בהשהיה', stateIdle: 'פנויה', stateOffline: 'לא מחוברת',
    percentLeft: '{percent}%, נשארו {minutes} דקות', willSave: 'הטיימלפס יישמר כשההדפסה תסתיים.',
    willNotSave: 'ההדפסה הזו לא יוצרת טיימלפס: הוא כבוי במדפסת.',
    statusConnection: 'חיבור סטטוס', fileAccess: 'גישה לקבצים', timelapseOnPrinter: 'טיימלפס במדפסת',
    videos: 'סרטונים', connected: 'מחובר', notConnected: 'לא מחובר', working: 'תקין', noAnswer: 'אין תשובה',
    checking: 'בבדיקה...', on: 'פועל', off: 'כבוי', unknown: 'לא ידוע', backupChannel: 'ערוץ גיבוי',
    filesBackupHelp: 'שירות הקבצים הרגיל (FTP) של המדפסת הזו לא עונה, ולכן האפליקציה משתמשת בערוץ הגיבוי (פורט 6000). הסרטונים ממשיכים להישמר. הפעלה מחדש של המדפסת בדרך כלל מחזירה את ה-FTP.',
    savedAndOnPrinter: '{saved} שמורים, {remote} במדפסת', savedOnly: '{saved} שמורים',
    savedUsbInternal: '{saved} שמורים. במדפסת: {remote} ב-USB, {internal} באחסון הפנימי',
    importOld: 'ייבוא {n} הסרטונים שבמדפסת', importing: 'מייבא...',
    importConfirm: 'להעתיק את כל {n} הסרטונים מהמדפסת לספרייה? זה יכול לקחת זמן. סרטונים שכבר נמצאים כאן ידולגו.',
    importConfirmDelete: 'אזהרה: האפשרות "מחיקה מהמדפסת" פועלת, ולכן הסרטונים יימחקו מהמדפסת אחרי ההעתקה.',
    noPrintersTitle: 'אין עדיין מדפסות', noPrintersText: 'הוסיפו מדפסת כדי להתחיל לשמור את סרטוני הטיימלפס שלה.',

    activityTitle: 'פעילות', onlyProblems: 'רק אזהרות ושגיאות', searchLog: 'חיפוש ביומן',
    time: 'זמן', level: 'רמה', message: 'הודעה', info: 'מידע', warning: 'אזהרה', error: 'שגיאה',
    general: 'כללי', noActivity: 'עוד לא קרה כלום.', currentOptions: 'האפשרויות הנוכחיות',
    changeOptions: 'שינוי אפשרויות', optConvertOn: 'הסרטונים מומרים', optConvertOff: 'נשמרים הקבצים המקוריים',

    watchOptions: 'אפשרויות מעקב', watchOptionsText: 'אלה אותן אפשרויות כמו הדגלים של כלי שורת הפקודה.',
    optSaveAll: 'לשמור גם הדפסות שנכשלו ובוטלו', optSaveAllHint: 'כבוי: נשמרות רק הדפסות שהושלמו.',
    optDelete: 'למחוק את הסרטון מהמדפסת אחרי שנשמר', optDeleteHint: 'כבוי: הסרטון נשאר גם במדפסת.',
    optConvert: 'להמיר את הסרטון עם ffmpeg', optConvertHint: 'כבוי: הקובץ נשמר בדיוק כפי שהמדפסת יצרה אותו (מומלץ למדפסות שיוצרות ‎.mp4).',
    optGpu: 'להשתמש בכרטיס NVIDIA להמרה', optGpuHint: 'כבוי: ההמרה רצה על המעבד.',
    optUpscale: 'להגדיל את הסרטון ל-1920x1080', optSpeed: 'מקדם קצב פריימים',
    optSpeedHint: '1 שומר על כל הפריימים. 0.3 שומר 30% מהפריימים, והסרטון פחות חלק.',
    telegram: 'טלגרם', telegramText: 'שליחת כל סרטון שנשמר לערוץ טלגרם (קבצים עד 49MB). השאירו ריק כדי לכבות.',
    botToken: 'טוקן הבוט', channelId: 'מזהה ערוץ או צ\'אט',
    checkConnection: 'בדיקת חיבור', removeToken: 'הסרת הטוקן',
    tokenSaved: 'טוקן שמור ומוסתר. הקלידו טוקן חדש רק כדי להחליף אותו.',
    telegramBotOk: 'הטוקן תקין: הבוט הוא ‎@{bot}.',
    telegramChatOk: 'הבוט מצליח להגיע אל "{chat}".',
    telegramNoChat: 'הוסיפו מזהה ערוץ או צ\'אט כדי לבדוק גם אותו.',
    telegramError_invalid_token: 'טלגרם לא מקבל את הטוקן הזה. העתיקו אותו שוב מ-‎@BotFather.',
    telegramError_chat_not_found: 'אבל הבוט לא מצליח להגיע לערוץ או לצ\'אט הזה. בדקו את המזהה, ושהבוט נוסף לערוץ (כמנהל) או לקבוצה.',
    telegramError_network: 'לא ניתן להגיע לטלגרם. בדקו את חיבור האינטרנט של המחשב הזה.',
    optKeep: 'להשאיר את הסרטון בספרייה אחרי השליחה', optKeepHint: 'כבוי: הקובץ נמחק אחרי העלאה מוצלחת.',
    saveOptions: 'שמירת האפשרויות', saved: 'נשמר',
    appearance: 'מראה', theme: 'ערכת צבעים', themeLight: 'בהיר', themeDark: 'כהה', themeSystem: 'כמו המכשיר',
    account: 'חשבון', loggedInAs: 'מחובר בתור {name}', changePassword: 'שינוי סיסמה',
    currentPassword: 'הסיסמה הנוכחית', newPassword: 'סיסמה חדשה', passwordChanged: 'הסיסמה שונתה.',
    libraryFolder: 'תיקיית הספרייה', libraryFolderText: 'הסרטונים נשמרים ב-{dir}.',
    rescan: 'סריקה מחדש של התיקייה', rescanDone: 'הספרייה תואמת עכשיו לתיקייה.',
    flag: 'דגל',
    restartHint: 'אם זה עדיין לא עובד, הפעילו את המדפסת מחדש ובדקו שוב.',

    // API access
    apiAccess: 'גישת API',
    apiAccessText: 'צרו טוקן כדי שאפליקציות וכלים אחרים יוכלו לקרוא את הספרייה ולהוריד סרטונים דרך HTTP, בלי להתחבר בדפדפן. שלחו אותו בכותרת Authorization: Bearer <token>. יש גם שרת MCP לסוכני AI — ראו את ה-README.',
    tokenNameLabel: 'למה מיועד הטוקן הזה?',
    tokenNamePlaceholder: 'לדוגמה: סקריפט גיבוי ל-NAS',
    createToken: 'יצירת טוקן',
    noTokens: 'אין עדיין טוקנים.',
    tokenCreated: 'הטוקן נוצר',
    tokenCreatedText: 'העתיקו אותו עכשיו — הוא מוצג רק הפעם הזו. אם איבדתם אותו, בטלו אותו וצרו חדש.',
    copy: 'העתקה', copied: 'הועתק', copyFailed: 'לא ניתן היה להעתיק אוטומטית — סמנו את הטוקן והעתיקו אותו ידנית.',
    revoke: 'ביטול', revokeConfirm: 'לבטל את הטוקן הזה? כל אפליקציה שמשתמשת בו תפסיק לעבוד.',
    tokenCreatedAt: 'נוצר {date}',
    tokenLastUsed: 'שימוש אחרון {date}', tokenNeverUsed: 'עדיין לא בשימוש',

    // notification channels
    channels: 'ערוצי התראות',
    channelsText: 'שליחת אירועי הדפסה לאימייל, טלגרם, וואטסאפ או Webhook. אפשר להוסיף כמה שרוצים ולבחור אילו אירועים כל ערוץ מקבל.',
    addChannel: 'הוספת ערוץ', editChannel: 'עריכת ערוץ',
    noChannels: 'אין עדיין ערוצים. הוסיפו אחד כדי לקבל התראה כשהדפסה מסתיימת.',
    selectType: 'בחרו סוג',
    channelName: 'שם', enabled: 'פעיל',
    sendEvents: 'שליחת האירועים האלה',
    evCompleted: 'הדפסות שהושלמו', evFailed: 'הדפסות שנכשלו או בוטלו',
    evAlert: 'תקלות (גישה לקבצים, שגיאות ייבוא)', evImport: 'ייבוא הסתיים',
    noEventsChosen: 'לא נבחרו אירועים',
    includeVideo: 'לצרף את סרטון הטיימלאפס',
    includeVideoHint: 'טלגרם מעלה את הקובץ; אימייל מצרף אותו אם הוא קטן מספיק. וואטסאפ ו-Webhook נשארים טקסט בלבד.',
    videoBadge: 'עם וידאו',
    typeEmail: 'אימייל', typeTelegram: 'טלגרם', typeWhatsapp: 'וואטסאפ', typeWebhook: 'Webhook',
    testChannel: 'שליחת בדיקה',
    testOk: 'הודעת בדיקה נשלחה.', testFailed: 'הבדיקה נכשלה: {error}',
    saveChannel: 'שמירת הערוץ', removeChannelConfirm: 'להסיר את הערוץ הזה?',
    secretSaved: 'שמור — השאירו ריק כדי לשמור אותו',
    smtpHost: 'שרת SMTP', smtpPort: 'פורט', smtpSecurity: 'אבטחה',
    smtpUser: 'שם משתמש', smtpPassword: 'סיסמה',
    mailFrom: 'כתובת השולח', mailTo: 'כתובת(ות) הנמען', mailToHint: 'כמה כתובות, מופרדות בפסיקים',
    secStarttls: 'STARTTLS (587)', secSsl: 'SSL (465)', secNone: 'ללא',
    waToken: 'אסימון גישה', waPhoneId: 'מזהה מספר טלפון', waTo: 'מספר הנמען',
    waToHint: 'בפורמט בינלאומי, למשל 15551234567',
    waNote: 'WhatsApp Cloud API שולח טקסט בלבד, ועשוי לדרוש תבנית הודעה מאושרת כדי להגיע אליכם מחוץ לחלון של 24 שעות.',
    webhookUrl: 'כתובת URL', webhookMethod: 'שיטה', webhookHeaders: 'כותרות מותאמות',
    headerName: 'כותרת', headerValue: 'ערך', addHeader: 'הוספת כותרת',

    notifications: 'התראות', notificationsUnread: 'התראות, {n} חדשות', clearAll: 'ניקוי הכול',
    noNotifications: 'אין עדיין התראות.',
    notificationsText: 'הפעמון למעלה מציג מה קרה: טיימלפס נשמר, הדפסה נכשלה או שיש בעיה במדפסת.',
    desktopNotifications: 'להציג התראות גם במחשב הזה',
    desktopNotificationsHint: 'עובד בדפדפן הזה כל עוד האפליקציה פתוחה בלשונית.',
    desktopUnsupported: 'התראות במחשב עובדות רק כשהאפליקציה נפתחת בכתובת http://localhost או דרך https.',
    desktopBlocked: 'הדפדפן חסם התראות לעמוד הזה. אפשרו אותן בהגדרות הדפדפן לאתר הזה והפעילו שוב.',
    notifVideoSaved: 'טיימלפס נשמר: {name} ({result})',
    notifPrintEnded: '{result}: {name}. הטיימלפס לא נשמר, כי נשמרות רק הדפסות שהושלמו.',
    notifVideoMissing: 'לא נשמר טיימלפס עבור {name}. פתחו את עמוד הפעילות כדי לראות למה.',
    notifFileAccessFailed: 'שירות הקבצים של המדפסת הזו לא עונה. נסו להפעיל את המדפסת מחדש.',
    notifFileAccessRestored: 'הגישה לקבצים של המדפסת הזו חזרה לעבוד.',
    notifFileAccessBackup: 'שירות הקבצים (FTP) של המדפסת הזו לא עונה. האפליקציה משתמשת בערוץ הגיבוי, והסרטונים ממשיכים להישמר.',
    notifImportFinished: 'הייבוא הסתיים: {count} סרטונים חדשים.',
    notifImportFailed: 'הייבוא נעצר באמצע ({count} סרטונים חדשים). פתחו את עמוד הפעילות כדי לראות למה.',
  },
};

function stored(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}
function store(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private window: keep in memory only */ }
}

const PrefsContext = createContext(null);

/** Language and theme, remembered in the browser. */
export function PrefsProvider({ children }) {
  const [lang, setLangState] = useState(() => (stored('tlm_lang', 'en') === 'he' ? 'he' : 'en'));
  const [theme, setThemeState] = useState(() => stored('tlm_theme', 'system'));
  const [systemDark, setSystemDark] = useState(
    () => window.matchMedia('(prefers-color-scheme: dark)').matches);

  useEffect(() => {
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e) => setSystemDark(e.matches);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  const dark = theme === 'dark' || (theme === 'system' && systemDark);
  useEffect(() => {
    const root = document.documentElement;
    root.lang = lang;
    root.dir = lang === 'he' ? 'rtl' : 'ltr';
    root.dataset.theme = dark ? 'dark' : 'light';
  }, [lang, dark]);

  const value = useMemo(() => ({
    lang, theme, dark,
    setLang: (l) => { store('tlm_lang', l); setLangState(l); },
    setTheme: (th) => { store('tlm_theme', th); setThemeState(th); },
    t: (key, vars) => {
      let text = TEXTS[lang][key] ?? TEXTS.en[key] ?? key;
      if (vars) for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, v);
      return text;
    },
  }), [lang, theme, dark]);

  return <PrefsContext.Provider value={value}>{children}</PrefsContext.Provider>;
}

export const usePrefs = () => useContext(PrefsContext);

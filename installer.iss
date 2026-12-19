; سكريبت Inno Setup لبناء برنامج تثبيت (Installer) لنظام أرشفة الكتب الرسمية
; لبناء المثبت: افتح هذا الملف ببرنامج Inno Setup Compiler (على ويندوز) واضغط Build
; أو استخدمه تلقائيًا عبر GitHub Actions الموجود في .github/workflows/build-windows.yml

#define MyAppName "نظام الأرشيف الرسمي"
#define MyAppVersion "2.0"
#define MyAppExeName "الأرشيف_الرسمي.exe"

[Setup]
AppId={{B7B0B9C4-4E1E-4C6E-9C6B-ARCHIVE00001}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; مجلد التثبيت باسم لاتيني (بعض الأدوات الأصلية لا تدعم المسارات غير اللاتينية على ويندوز)
DefaultDirName={autopf}\ArchiveApp
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=تثبيت_الارشيف_الرسمي
Compression=lzma2
SolidCompression=yes
DiskSpanning=no
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات إضافية:"

[Files]
; البرنامج بنمط onedir: ملف EXE + _internal + tesseract + models\tessdata + ollama
Source: "dist\الأرشيف_الرسمي\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; حزمة النموذج اللغوي (اختيارية، عدة GB) لا تُضم داخل المثبت: إن وُجد مجلد model_pack بجانب
; ملف التثبيت (مثلاً على USB) يُنسخ كما هو، ويتحقق البرنامج من بصمات ملفاته عند أول تشغيل.
Source: "{src}\model_pack\*"; DestDir: "{app}\model_pack"; Flags: external recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\إلغاء التثبيت"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل البرنامج الآن"; Flags: nowait postinstall skipifsilent

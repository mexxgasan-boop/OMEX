# Дополняет сценарий установщика из electron-builder (node_modules/app-builder-lib/templates/nsis).

!include "WinMessages.nsh"
!include "${BUILD_RESOURCES_DIR}\..\..\build\installed-files.nsh"

ManifestDPIAware true

!ifdef BUILD_UNINSTALLER
  SpaceTexts none
  !define UNINSTALL_SECTION_NAME "${PRODUCT_NAME}"
  !define MUI_COMPONENTSPAGE_TEXT_TOP "$(removalHint)"
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW un.nameRemoveButton

  # Удаление начинается сразу после выбора, поэтому «Далее» на кнопке вводило бы в заблуждение.
  Function un.nameRemoveButton
    GetDlgItem $0 $HWNDPARENT 1
    SendMessage $0 ${WM_SETTEXT} 0 "STR:$(^UninstallBtn)"
  FunctionEnd
!endif

!macro customHeader
  # Нужно макросу _CHECK_APP_RUNNING. Подключать раньше нельзя: внутри вызываются плагины, а их папка ещё не задана.
  !include "getProcessInfo.nsh"
  Var pid

  !ifdef BUILD_UNINSTALLER
    LangString userData ${LANG_RUSSIAN} "Проекты, настройки, журналы и модели"
    LangString userData ${LANG_ENGLISH} "Projects, settings, logs and models"
    LangString removalHint ${LANG_RUSSIAN} "Видео и готовые клипы останутся на диске. Проекты и настройки удаляются, только если отметить их ниже."
    LangString removalHint ${LANG_ENGLISH} "Your videos and clips stay on the disk. Projects and settings are removed only if you select them below."
  !endif
!macroend

# Сначала просим закрыться: приложение остановит backend и сохранит состояние.
# Если не вышло за отведённое время, действует штатный способ — принудительный.
!macro customCheckAppRunning
  !insertmacro IS_POWERSHELL_AVAILABLE
  !insertmacro FIND_PROCESS "${APP_EXECUTABLE_FILENAME}" $R0
  ${if} $R0 == 0
    MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "$(appRunning)" /SD IDOK IDOK +2
    Quit
    DetailPrint "$(appClosing)"
    nsExec::Exec `"$SYSDIR\taskkill.exe" /IM "${APP_EXECUTABLE_FILENAME}"`
    Pop $0
    ${forEach} $R1 1 12 + 1
      Sleep 500
      !insertmacro FIND_PROCESS "${APP_EXECUTABLE_FILENAME}" $R0
      ${if} $R0 != 0
        ${exitFor}
      ${endIf}
    ${next}
    ${if} $R0 == 0
      !insertmacro _CHECK_APP_RUNNING
    ${endIf}
  ${endIf}
!macroend

!macro customInstall
  # Остаётся, если прошлое удаление или обновление прервалось.
  RMDir /r "$INSTDIR\.removed"

  # Установщик сохраняет свою копию для автообновления, которого пока нет.
  ${if} $installMode == "all"
    SetShellVarContext current
  ${endIf}
  Delete "$LOCALAPPDATA\${APP_INSTALLER_STORE_FILE}"
  ${StdUtils.GetParentPath} $0 "$LOCALAPPDATA\${APP_INSTALLER_STORE_FILE}"
  RMDir $0
  ${if} $installMode == "all"
    SetShellVarContext all
  ${endIf}
!macroend

# Штатный деинсталлятор стирает папку приложения целиком, в том числе при обновлении. Если пользователь
# выбрал в ней место для видео, они бы пропали. Поэтому удаляется только то, что положил установщик.
!macro customRemoveFiles
  SetOutPath $TEMP
  removeFiles:
  RMDir /r "$INSTDIR\.removed"
  CreateDirectory "$INSTDIR\.removed"
  ClearErrors
  !insertmacro forEachInstalledFile setAside
  ${if} ${Errors}
    # Какой-то файл занят. Возвращаем остальные на место, чтобы приложение осталось рабочим.
    !insertmacro forEachInstalledFile putBack
    RMDir "$INSTDIR\.removed"
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(appCannotBeClosed)" /SD IDCANCEL IDRETRY removeFiles
    Abort
  ${endIf}
  RMDir /r "$INSTDIR\.removed"
  RMDir $INSTDIR
!macroend

!macro setAside NAME
  ${if} ${FileExists} "$INSTDIR\${NAME}"
    Rename "$INSTDIR\${NAME}" "$INSTDIR\.removed\${NAME}"
  ${endIf}
!macroend

!macro putBack NAME
  ${if} ${FileExists} "$INSTDIR\.removed\${NAME}"
    Rename "$INSTDIR\.removed\${NAME}" "$INSTDIR\${NAME}"
  ${endIf}
!macroend

# Второй пункт в списке удаления. По умолчанию выключен; при тихом удалении и обновлении не выполняется.
!macro customUnInstallSection
  Section /o "un.$(userData)"
    SetShellVarContext current
    Delete "$LOCALAPPDATA\${PRODUCT_NAME}\mexedit.db*"
    RMDir /r "$LOCALAPPDATA\${PRODUCT_NAME}\backups"
    RMDir /r "$LOCALAPPDATA\${PRODUCT_NAME}\covers"
    RMDir /r "$LOCALAPPDATA\${PRODUCT_NAME}\logs"
    RMDir /r "$LOCALAPPDATA\${PRODUCT_NAME}\models"
    RMDir /r "$LOCALAPPDATA\${PRODUCT_NAME}\shell"
    RMDir "$LOCALAPPDATA\${PRODUCT_NAME}"
  SectionEnd
!macroend

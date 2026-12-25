#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"

#include "WhiteoutHUD.generated.h"

class AWhiteoutCharacter;

/**
 * Временный интерфейс: подсказка у объекта, ответ сервера и состояние тела с причиной.
 * Рисуется без ассетов; настоящий интерфейс появится на этапе 9.
 */
UCLASS()
class WHITEOUT_API AWhiteoutHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

private:
	void DrawPrompt(const AWhiteoutCharacter& Person);
	void DrawBody(const AWhiteoutCharacter& Person);
	void DrawDebug(const AWhiteoutCharacter& Person);
	void DrawCentered(const FText& Line, float ScreenY, const FLinearColor& LineColor, float Scale);
};

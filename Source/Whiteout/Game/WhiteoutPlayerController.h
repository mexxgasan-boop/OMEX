#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"

#include "WhiteoutPlayerController.generated.h"

class UWhiteoutInput;

UCLASS()
class WHITEOUT_API AWhiteoutPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	/** Действия локального игрока. Создаются при первом обращении. */
	const UWhiteoutInput& GetInput();

	/** Сервер: игрок уходит. Состояние персонажа нужно запомнить, пока он ещё в мире. */
	virtual void PawnLeavingGame() override;

	/** Хост закрыл игру: движок вернёт нас в меню, а мы объясняем почему. */
	virtual void ClientReturnToMainMenuWithTextReason_Implementation(const FText& ReturnReason) override;

protected:
	virtual void SetupInputComponent() override;

private:
	UPROPERTY(Transient)
	TObjectPtr<UWhiteoutInput> Input;
};

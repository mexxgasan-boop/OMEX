#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"

#include "WhiteoutInput.generated.h"

class UInputAction;
class UInputMappingContext;
struct FKey;

/** Управление. Действия и клавиши создаются в коде, поэтому отдельные ассеты для них не нужны. */
UCLASS()
class WHITEOUT_API UWhiteoutInput : public UObject
{
	GENERATED_BODY()

public:
	void Build();

	UPROPERTY()
	TObjectPtr<UInputMappingContext> Context;

	UPROPERTY()
	TObjectPtr<UInputAction> MoveForward;

	UPROPERTY()
	TObjectPtr<UInputAction> MoveRight;

	UPROPERTY()
	TObjectPtr<UInputAction> LookYaw;

	UPROPERTY()
	TObjectPtr<UInputAction> LookPitch;

	/** Взаимодействие: нажать или удерживать. */
	UPROPERTY()
	TObjectPtr<UInputAction> Use;

private:
	UInputAction* AddAction(const TCHAR* ActionName, bool bIsButton);
	void MapKey(const UInputAction* Action, const FKey& Key, bool bNegate = false);
};

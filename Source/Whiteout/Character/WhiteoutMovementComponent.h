#pragma once

#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"

#include "WhiteoutMovementComponent.generated.h"

/** Ходьба: замёрзший идёт медленнее, а против ветра трудно идти любому. */
UCLASS()
class WHITEOUT_API UWhiteoutMovementComponent : public UCharacterMovementComponent
{
	GENERATED_BODY()

public:
	UWhiteoutMovementComponent();

	virtual float GetMaxSpeed() const override;
};

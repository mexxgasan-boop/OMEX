#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameState.h"

#include "WhiteoutGameState.generated.h"

class UWhiteoutItemComponent;
class UWhiteoutWeatherComponent;

/** Общее состояние мира, которое видят все: погода, предметы, время миссии. */
UCLASS()
class WHITEOUT_API AWhiteoutGameState : public AGameState
{
	GENERATED_BODY()

public:
	AWhiteoutGameState();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	UWhiteoutWeatherComponent& GetWeather() const { return *Weather; }
	UWhiteoutItemComponent& GetItems() const { return *Items; }

	/** Начало миссии по серверным часам; 0, пока группа собирается. */
	double GetMissionStartTime() const { return MissionStartTime; }

protected:
	virtual void HandleMatchHasStarted() override;

private:
	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UWhiteoutWeatherComponent> Weather;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UWhiteoutItemComponent> Items;

	UPROPERTY(Replicated)
	double MissionStartTime = 0.0;
};

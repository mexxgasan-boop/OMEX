#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "WhiteoutCore/SnowTracks.h"

#include "WhiteoutFeetComponent.generated.h"

class USoundAttenuation;
class USoundBase;
struct FHitResult;

/**
 * Ноги персонажа: след и звук шага появляются в тот момент, когда стопа касается земли.
 * Работает у каждого игрока сам по себе — для всех персонажей, которых он видит.
 */
UCLASS()
class WHITEOUT_API UWhiteoutFeetComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UWhiteoutFeetComponent();

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

private:
	struct FFoot
	{
		FName Ankle;
		FName Toe;
		bool bLeft = false;
		/** Насколько щиколотка выше подошвы, когда человек просто стоит. */
		float SoleOffsetCm = 0.0f;
		Whiteout::FFootContact Contact;
	};

	void StepBySkeleton(FFoot& Foot);
	void StepByDistance();
	bool FindGround(const FVector& Above, FHitResult& Ground) const;
	void Touch(const FHitResult& Ground, float YawDeg, bool bLeft);

	FFoot Feet[2];
	bool bHasSkeleton = false;

	// Запасной способ для фигуры без скелета.
	FVector LastPlace = FVector::ZeroVector;
	float WalkedCm = 0.0f;
	bool bNextLeft = true;

	int32 LastSound = INDEX_NONE;

	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> SnowSounds;

	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> HardSounds;

	UPROPERTY(Transient)
	TObjectPtr<USoundAttenuation> Attenuation;
};

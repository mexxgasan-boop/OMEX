#include "Character/WhiteoutMovementComponent.h"

#include "Character/WhiteoutCharacter.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Weather/WhiteoutWeatherComponent.h"

UWhiteoutMovementComponent::UWhiteoutMovementComponent()
{
	MaxWalkSpeed = AWhiteoutCharacter::WalkSpeedCms;
	MaxAcceleration = 900.0f;
	BrakingDecelerationWalking = 900.0f;
	bOrientRotationToMovement = true;
	RotationRate = FRotator(0.0f, 420.0f, 0.0f);
	MaxStepHeight = 40.0f;
}

float UWhiteoutMovementComponent::GetMaxSpeed() const
{
	const float BaseSpeed = Super::GetMaxSpeed();
	const AWhiteoutCharacter* Person = Cast<AWhiteoutCharacter>(CharacterOwner);
	if (!Person)
	{
		return BaseSpeed;
	}
	const UWhiteoutConditionComponent& Condition = Person->GetCondition();
	float Factor = Condition.GetSpeedFactor();

	const UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(GetWorld());
	if (Weather && !Condition.IsSheltered())
	{
		// Средний ветер и общее направление, без порывов: сервер и клиент получают одно число.
		const FVector Downwind = FRotator(0.0f, Weather->GetState().HeadingDeg, 0.0f).Vector();
		const float AgainstWind = -static_cast<float>(FVector::DotProduct(GetCurrentAcceleration().GetSafeNormal2D(), Downwind));
		Factor *= Whiteout::WalkFactorInWind(Weather->Sample().MeanWindMs, AgainstWind);
	}
	return BaseSpeed * Factor;
}

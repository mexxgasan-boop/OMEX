#include "Interaction/WhiteoutInteractionComponent.h"

#include "Character/WhiteoutCharacter.h"
#include "CollisionQueryParams.h"
#include "CollisionShape.h"
#include "Engine/EngineTypes.h"
#include "Engine/OverlapResult.h"
#include "Engine/World.h"

namespace
{
	/** Запас сервера на то, что клиент видит персонажа чуть впереди. */
	constexpr float ServerSlackCm = 60.0f;

	/** Объект должен быть примерно перед камерой: косинус допустимого угла. */
	constexpr float FocusMinDot = 0.35f;
}

UWhiteoutInteractionComponent::UWhiteoutInteractionComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.1f;
	SetIsReplicatedByDefault(true);
}

void UWhiteoutInteractionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	const AWhiteoutCharacter* User = GetOwner<AWhiteoutCharacter>();
	if (User && User->IsLocallyControlled())
	{
		UpdateFocus();
	}
	if (User && User->HasAuthority())
	{
		const IWhiteoutInteractable* Work = Cast<IWhiteoutInteractable>(Held.Get());
		if (Work && !CanReach(*Work, ServerSlackCm))
		{
			StopHold();
		}
	}
}

void UWhiteoutInteractionComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	// Отключившийся не должен вечно крутить стартер.
	StopHold();
	Super::EndPlay(EndPlayReason);
}

void UWhiteoutInteractionComponent::UpdateFocus()
{
	const AWhiteoutCharacter* User = GetOwner<AWhiteoutCharacter>();
	const FVector Center = User->GetActorLocation();
	const FVector Forward = User->GetControlRotation().Vector().GetSafeNormal2D();

	TArray<FOverlapResult> Nearby;
	FCollisionQueryParams Query;
	Query.AddIgnoredActor(User);
	GetWorld()->OverlapMultiByObjectType(Nearby, Center, FQuat::Identity,
		FCollisionObjectQueryParams(FCollisionObjectQueryParams::AllObjects), FCollisionShape::MakeSphere(ReachCm), Query);

	AActor* Best = nullptr;
	float BestScore = -1.0f;
	for (const FOverlapResult& Overlap : Nearby)
	{
		AActor* Candidate = Overlap.GetActor();
		const IWhiteoutInteractable* Interactable = Cast<IWhiteoutInteractable>(Candidate);
		if (!Interactable || !CanReach(*Interactable, 0.0f) || Interactable->GetPrompt(*User).IsEmpty())
		{
			continue;
		}
		const FVector Offset = Interactable->GetInteractionPoint() - Center;
		const float Facing = static_cast<float>(FVector::DotProduct(Offset.GetSafeNormal2D(), Forward));
		if (Facing < FocusMinDot)
		{
			continue;
		}
		const float Score = Facing - 0.5f * static_cast<float>(Offset.Size()) / ReachCm;
		if (Score > BestScore)
		{
			BestScore = Score;
			Best = Candidate;
		}
	}
	Focus = Best;
}

void UWhiteoutInteractionComponent::Press()
{
	if (AActor* Target = Focus.Get())
	{
		Request(*Target);
	}
}

void UWhiteoutInteractionComponent::Release()
{
	ServerRelease();
}

void UWhiteoutInteractionComponent::Request(AActor& Target)
{
	if (const IWhiteoutInteractable* Interactable = Cast<IWhiteoutInteractable>(&Target))
	{
		ServerInteract(&Target, Interactable->GetInteractionState());
	}
}

void UWhiteoutInteractionComponent::ServerInteract_Implementation(AActor* Target, uint8 SeenState)
{
	StopHold();
	const EWhiteoutInteractResult Result = TryInteract(Target, SeenState);
	if (Result == EWhiteoutInteractResult::HoldStarted)
	{
		Held = Target;
	}
	ClientResult(Result);
}

EWhiteoutInteractResult UWhiteoutInteractionComponent::TryInteract(AActor* Target, uint8 SeenState)
{
	AWhiteoutCharacter* User = GetOwner<AWhiteoutCharacter>();
	IWhiteoutInteractable* Interactable = Cast<IWhiteoutInteractable>(Target);
	if (!Interactable)
	{
		// Пока просьба шла по сети, предмет уже подобрали и он исчез из мира.
		return EWhiteoutInteractResult::AlreadyDone;
	}
	if (!User || !CanReach(*Interactable, ServerSlackCm))
	{
		return EWhiteoutInteractResult::TooFar;
	}
	if (Interactable->GetInteractionState() != SeenState)
	{
		return EWhiteoutInteractResult::AlreadyDone;
	}
	return Interactable->Interact(*User);
}

void UWhiteoutInteractionComponent::ServerRelease_Implementation()
{
	StopHold();
}

void UWhiteoutInteractionComponent::StopHold()
{
	AWhiteoutCharacter* User = GetOwner<AWhiteoutCharacter>();
	IWhiteoutInteractable* Work = Cast<IWhiteoutInteractable>(Held.Get());
	Held = nullptr;
	if (User && Work)
	{
		Work->EndHold(*User);
	}
}

void UWhiteoutInteractionComponent::ClientResult_Implementation(EWhiteoutInteractResult Result)
{
	LastResult = Result;
	LastResultTime = GetWorld()->GetTimeSeconds();
}

bool UWhiteoutInteractionComponent::CanReach(const IWhiteoutInteractable& Target, float SlackCm) const
{
	return FVector::DistSquared(Target.GetInteractionPoint(), GetOwner()->GetActorLocation()) <= FMath::Square(static_cast<double>(ReachCm + SlackCm));
}

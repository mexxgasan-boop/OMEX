#include "World/WhiteoutPickup.h"

#include "Character/WhiteoutCharacter.h"
#include "CollisionQueryParams.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/HitResult.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutGameState.h"
#include "Game/WhiteoutSettings.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"

AWhiteoutPickup::AWhiteoutPickup()
{
	bReplicates = true;

	Base = CreateDefaultSubobject<USceneComponent>(TEXT("Base"));
	SetRootComponent(Base);

	// Заглушка: куб размером с канистру.
	static const ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Base);
	Body->SetStaticMesh(Cube.Object);
	Body->SetRelativeLocation(FVector(0.0f, 0.0f, 22.5f));
	Body->SetRelativeScale3D(FVector(0.34f, 0.17f, 0.45f));
	Body->SetCollisionProfileName(UCollisionProfile::BlockAllDynamic_ProfileName);
	// Предмет под ногами не должен подбрасывать или останавливать персонажа.
	Body->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	Body->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
}

void AWhiteoutPickup::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutPickup, Def);
}

void AWhiteoutPickup::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	OnRep_Def();
}

void AWhiteoutPickup::OnRep_Def()
{
	if (Def == EWhiteoutItem::FuelCan)
	{
		UWhiteoutSettings::UseMesh(*Body, UWhiteoutSettings::Get().FuelCanMesh);
	}
}

void AWhiteoutPickup::BeginPlay()
{
	Super::BeginPlay();
	const AWhiteoutGameState* State = GetWorld()->GetGameState<AWhiteoutGameState>();
	if (HasAuthority() && State && ItemId == 0)
	{
		ItemId = State->GetItems().CreateItem(Def, 1, Whiteout::FHolder::World());
	}
}

AWhiteoutPickup* AWhiteoutPickup::Drop(UWorld& World, UWhiteoutItemComponent& Items, const FWhiteoutItemEntry& Entry, uint32 ParticipantId, const FVector& Near)
{
	if (Items.MoveItem(Entry.Id, Whiteout::FHolder::Player(ParticipantId), Whiteout::FHolder::World()) != Whiteout::EItemResult::Ok)
	{
		return nullptr;
	}
	FHitResult Ground;
	FVector Place = Near;
	if (World.LineTraceSingleByChannel(Ground, Near, Near - FVector(0.0f, 0.0f, 1000.0f), ECC_WorldStatic))
	{
		Place = Ground.ImpactPoint;
	}
	const FTransform Transform(Place);
	AWhiteoutPickup* Pickup = World.SpawnActorDeferred<AWhiteoutPickup>(StaticClass(), Transform, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	Pickup->ItemId = Entry.Id; // та же запись реестра, а не новый предмет
	Pickup->Def = Entry.Def;
	Pickup->FinishSpawning(Transform);
	return Pickup;
}

FText AWhiteoutPickup::GetPrompt(const AWhiteoutCharacter& User) const
{
	return FText::Format(NSLOCTEXT("Whiteout", "PickUp", "Взять: {0}"), UWhiteoutItemComponent::GetInfo(Def).Name);
}

FVector AWhiteoutPickup::GetInteractionPoint() const
{
	return Body->Bounds.Origin;
}

EWhiteoutInteractResult AWhiteoutPickup::Interact(AWhiteoutCharacter& User)
{
	const AWhiteoutGameState* State = GetWorld()->GetGameState<AWhiteoutGameState>();
	if (!State)
	{
		return EWhiteoutInteractResult::NotPossible;
	}
	switch (State->GetItems().MoveItem(ItemId, Whiteout::FHolder::World(), Whiteout::FHolder::Player(User.GetParticipantId())))
	{
	case Whiteout::EItemResult::Ok:
		Destroy();
		return EWhiteoutInteractResult::Done;
	case Whiteout::EItemResult::TooHeavy:
		return EWhiteoutInteractResult::TooHeavy;
	case Whiteout::EItemResult::UnknownItem:
	case Whiteout::EItemResult::NotThere:
	case Whiteout::EItemResult::BadCount:
		break;
	}
	return EWhiteoutInteractResult::AlreadyDone;
}

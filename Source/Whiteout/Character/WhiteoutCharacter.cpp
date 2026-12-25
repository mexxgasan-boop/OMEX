#include "Character/WhiteoutCharacter.h"

#include "Animation/AnimInstance.h"
#include "Camera/CameraComponent.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Character/WhiteoutFeetComponent.h"
#include "Character/WhiteoutMovementComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "EnhancedInputComponent.h"
#include "Game/WhiteoutInput.h"
#include "Game/WhiteoutPlayerController.h"
#include "Game/WhiteoutPlayerState.h"
#include "Game/WhiteoutSettings.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputAction.h"
#include "InputActionValue.h"
#include "Interaction/WhiteoutInteractionComponent.h"
#include "UObject/ConstructorHelpers.h"
#include "Whiteout.h"

namespace
{
	constexpr float HalfHeightCm = 90.0f;
}

AWhiteoutCharacter::AWhiteoutCharacter(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<UWhiteoutMovementComponent>(ACharacter::CharacterMovementComponentName))
{
	PrimaryActorTick.bCanEverTick = true;
	bAlwaysRelevant = true; // шестеро в группе: никто не должен пропадать вдали
	bUseControllerRotationYaw = false;

	GetCapsuleComponent()->InitCapsuleSize(35.0f, HalfHeightCm);

	GetMesh()->SetRelativeLocationAndRotation(FVector(0.0f, 0.0f, -HalfHeightCm - 2.0f), FRotator(0.0f, -90.0f, 0.0f));
	// Товарищ за спиной тоже оставляет следы, поэтому его ноги двигаются и вне кадра.
	GetMesh()->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	StandIn = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("StandIn"));
	StandIn->SetupAttachment(GetCapsuleComponent());
	StandIn->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	StandIn->SetRelativeScale3D(FVector(0.55f, 0.55f, 1.8f));
	static const ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	StandIn->SetStaticMesh(Cylinder.Object);

	CameraArm = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraArm"));
	CameraArm->SetupAttachment(GetCapsuleComponent());
	CameraArm->SetRelativeLocation(FVector(0.0f, 0.0f, 55.0f));
	CameraArm->TargetArmLength = 290.0f;
	CameraArm->SocketOffset = FVector(0.0f, 55.0f, 12.0f);
	CameraArm->bUsePawnControlRotation = true;
	CameraArm->bEnableCameraLag = true;
	CameraArm->CameraLagSpeed = 9.0f;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(CameraArm, USpringArmComponent::SocketName);
	Camera->bUsePawnControlRotation = false;
	Camera->SetFieldOfView(75.0f);

	Condition = CreateDefaultSubobject<UWhiteoutConditionComponent>(TEXT("Condition"));
	Interaction = CreateDefaultSubobject<UWhiteoutInteractionComponent>(TEXT("Interaction"));
	Feet = CreateDefaultSubobject<UWhiteoutFeetComponent>(TEXT("Feet"));
}

void AWhiteoutCharacter::PostInitializeComponents()
{
	Super::PostInitializeComponents();

	const UWhiteoutSettings& Settings = UWhiteoutSettings::Get();
	USkeletalMesh* Person = UWhiteoutSettings::Load(Settings.CharacterMesh);
	if (!Person)
	{
		UE_LOG(LogWhiteout, Warning, TEXT("Character mesh %s not found, using a cylinder"), *Settings.CharacterMesh.ToString());
		return;
	}
	StandIn->SetVisibility(false);
	GetMesh()->SetSkeletalMeshAsset(Person);
	if (UClass* Animation = Settings.CharacterAnim.LoadSynchronous())
	{
		GetMesh()->SetAnimInstanceClass(Animation);
	}
}

uint32 AWhiteoutCharacter::GetParticipantId() const
{
	const AWhiteoutPlayerState* Participant = GetPlayerState<AWhiteoutPlayerState>();
	return Participant ? Participant->GetParticipantId() : 0;
}

void AWhiteoutCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);

	UEnhancedInputComponent* Bindings = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	AWhiteoutPlayerController* Human = GetController<AWhiteoutPlayerController>();
	if (!Bindings || !Human)
	{
		UE_LOG(LogWhiteout, Error, TEXT("Input is not bound: the project must use Enhanced Input and AWhiteoutPlayerController"));
		return;
	}
	const UWhiteoutInput& Actions = Human->GetInput();
	Bindings->BindAction(Actions.MoveForward.Get(), ETriggerEvent::Triggered, this, &AWhiteoutCharacter::OnMoveForward);
	Bindings->BindAction(Actions.MoveRight.Get(), ETriggerEvent::Triggered, this, &AWhiteoutCharacter::OnMoveRight);
	Bindings->BindAction(Actions.LookYaw.Get(), ETriggerEvent::Triggered, this, &AWhiteoutCharacter::OnLookYaw);
	Bindings->BindAction(Actions.LookPitch.Get(), ETriggerEvent::Triggered, this, &AWhiteoutCharacter::OnLookPitch);
	Bindings->BindAction(Actions.Use.Get(), ETriggerEvent::Started, this, &AWhiteoutCharacter::OnUsePressed);
	Bindings->BindAction(Actions.Use.Get(), ETriggerEvent::Completed, this, &AWhiteoutCharacter::OnUseReleased);
}

void AWhiteoutCharacter::OnMoveForward(const FInputActionValue& Value)
{
	AddMovementInput(FRotator(0.0f, GetControlRotation().Yaw, 0.0f).Vector(), Value.Get<float>());
}

void AWhiteoutCharacter::OnMoveRight(const FInputActionValue& Value)
{
	AddMovementInput(FRotator(0.0f, GetControlRotation().Yaw + 90.0f, 0.0f).Vector(), Value.Get<float>());
}

void AWhiteoutCharacter::OnLookYaw(const FInputActionValue& Value)
{
	AddControllerYawInput(Value.Get<float>());
}

void AWhiteoutCharacter::OnLookPitch(const FInputActionValue& Value)
{
	AddControllerPitchInput(Value.Get<float>());
}

void AWhiteoutCharacter::OnUsePressed()
{
	Interaction->Press();
}

void AWhiteoutCharacter::OnUseReleased()
{
	Interaction->Release();
}

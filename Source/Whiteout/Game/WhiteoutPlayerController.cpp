#include "Game/WhiteoutPlayerController.h"

#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "EnhancedInputSubsystems.h"
#include "Game/WhiteoutGameMode.h"
#include "Game/WhiteoutInput.h"
#include "InputMappingContext.h"
#include "Online/WhiteoutSessionSubsystem.h"

const UWhiteoutInput& AWhiteoutPlayerController::GetInput()
{
	if (!Input)
	{
		Input = NewObject<UWhiteoutInput>(this);
		Input->Build();
	}
	return *Input;
}

void AWhiteoutPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	if (UEnhancedInputLocalPlayerSubsystem* Subsystem = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
	{
		Subsystem->AddMappingContext(GetInput().Context, 0);
	}
}

void AWhiteoutPlayerController::PawnLeavingGame()
{
	if (AWhiteoutGameMode* GameMode = GetWorld()->GetAuthGameMode<AWhiteoutGameMode>())
	{
		GameMode->RememberPlayer(*this);
	}
	Super::PawnLeavingGame();
}

void AWhiteoutPlayerController::ClientReturnToMainMenuWithTextReason_Implementation(const FText& ReturnReason)
{
	if (UWhiteoutSessionSubsystem* Sessions = UGameInstance::GetSubsystem<UWhiteoutSessionSubsystem>(GetGameInstance()))
	{
		Sessions->OnHostClosedGame();
	}
	Super::ClientReturnToMainMenuWithTextReason_Implementation(ReturnReason);
}

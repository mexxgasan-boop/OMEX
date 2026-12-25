#include "Game/WhiteoutHUD.h"

#include "Character/WhiteoutCharacter.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "Game/WhiteoutGameState.h"
#include "GameFramework/PlayerState.h"
#include "HAL/IConsoleManager.h"
#include "Interaction/WhiteoutInteractionComponent.h"
#include "Items/WhiteoutItemComponent.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "World/WhiteoutGenerator.h"
#include "World/WhiteoutShelter.h"

static TAutoConsoleVariable<int32> CVarWhiteoutDebug(
	TEXT("whiteout.Debug"),
	0,
	TEXT("1: show weather, temperatures, ping and participants on screen."));

namespace
{
	constexpr double NoticeSeconds = 2.5;

	const FLinearColor Plain(0.86f, 0.90f, 0.94f, 0.95f);
	const FLinearColor Warning(1.0f, 0.62f, 0.28f, 0.95f);
	const FLinearColor Danger(1.0f, 0.30f, 0.22f, 1.0f);

	FText DescribeStage(Whiteout::EColdStage Stage)
	{
		switch (Stage)
		{
		case Whiteout::EColdStage::Normal:
			break;
		case Whiteout::EColdStage::Chilled:
			return NSLOCTEXT("Whiteout", "StageChilled", "Вы мёрзнете");
		case Whiteout::EColdStage::Mild:
			return NSLOCTEXT("Whiteout", "StageMild", "Вас бьёт дрожь, руки не слушаются");
		case Whiteout::EColdStage::Moderate:
			return NSLOCTEXT("Whiteout", "StageModerate", "Переохлаждение: ноги заплетаются");
		case Whiteout::EColdStage::Severe:
			return NSLOCTEXT("Whiteout", "StageSevere", "Вы на пределе: нужно тепло");
		}
		return FText::GetEmpty();
	}

	FText DescribeCause(Whiteout::EColdCause Cause)
	{
		switch (Cause)
		{
		case Whiteout::EColdCause::None:
			break;
		case Whiteout::EColdCause::AirTemperature:
			return NSLOCTEXT("Whiteout", "CauseAir", "Причина: мороз. Найдите тепло");
		case Whiteout::EColdCause::Wind:
			return NSLOCTEXT("Whiteout", "CauseWind", "Причина: ветер. Укройтесь от него");
		case Whiteout::EColdCause::WetClothes:
			return NSLOCTEXT("Whiteout", "CauseWet", "Причина: мокрая одежда. Просушите её у тепла");
		case Whiteout::EColdCause::ThinClothes:
			return NSLOCTEXT("Whiteout", "CauseThin", "Причина: лёгкая одежда. Нужна теплее");
		case Whiteout::EColdCause::Idle:
			return NSLOCTEXT("Whiteout", "CauseIdle", "Причина: вы стоите. Двигайтесь");
		case Whiteout::EColdCause::Exhausted:
			return NSLOCTEXT("Whiteout", "CauseExhausted", "Причина: нет сил даже дрожать. Поешьте");
		}
		return FText::GetEmpty();
	}

	FText DescribeRefusal(EWhiteoutInteractResult Result)
	{
		switch (Result)
		{
		case EWhiteoutInteractResult::Done:
		case EWhiteoutInteractResult::HoldStarted:
			break;
		case EWhiteoutInteractResult::AlreadyDone:
			return NSLOCTEXT("Whiteout", "RefusalLate", "Кто-то успел раньше");
		case EWhiteoutInteractResult::TooFar:
			return NSLOCTEXT("Whiteout", "RefusalFar", "Слишком далеко");
		case EWhiteoutInteractResult::NotPossible:
			return NSLOCTEXT("Whiteout", "RefusalNo", "Сейчас не получится");
		case EWhiteoutInteractResult::TooHeavy:
			return NSLOCTEXT("Whiteout", "RefusalHeavy", "Слишком тяжело: сначала что-нибудь оставьте");
		}
		return FText::GetEmpty();
	}
}

void AWhiteoutHUD::DrawHUD()
{
	Super::DrawHUD();
	const AWhiteoutCharacter* Person = Cast<AWhiteoutCharacter>(GetOwningPawn());
	if (!Canvas || !Person)
	{
		return;
	}
	DrawPrompt(*Person);
	DrawBody(*Person);
	if (CVarWhiteoutDebug.GetValueOnGameThread() != 0)
	{
		DrawDebug(*Person);
	}
}

void AWhiteoutHUD::DrawCentered(const FText& Line, float ScreenY, const FLinearColor& LineColor, float Scale)
{
	const FString Text = Line.ToString();
	UFont* Font = GEngine->GetMediumFont();
	float Width = 0.0f;
	float Height = 0.0f;
	GetTextSize(Text, Width, Height, Font, Scale);
	DrawText(Text, LineColor, (Canvas->ClipX - Width) * 0.5f, ScreenY, Font, Scale);
}

void AWhiteoutHUD::DrawPrompt(const AWhiteoutCharacter& Person)
{
	const UWhiteoutInteractionComponent& Hands = Person.GetInteraction();
	const float LineY = Canvas->ClipY * 0.72f;

	if (GetWorld()->GetTimeSeconds() - Hands.GetLastResultTime() < NoticeSeconds)
	{
		DrawCentered(DescribeRefusal(Hands.GetLastResult()), LineY - 34.0f, Warning, 1.2f);
	}

	const AActor* Focus = Hands.GetFocus();
	if (const IWhiteoutInteractable* Interactable = Cast<IWhiteoutInteractable>(Focus))
	{
		DrawCentered(FText::Format(NSLOCTEXT("Whiteout", "PromptKey", "[E] {0}"), Interactable->GetPrompt(Person)), LineY, Plain, 1.3f);
	}
	const AWhiteoutGenerator* Generator = Cast<AWhiteoutGenerator>(Focus);
	if (Generator && Generator->GetStartProgress() > 0.0f)
	{
		constexpr float BarWidth = 260.0f;
		const float Left = (Canvas->ClipX - BarWidth) * 0.5f;
		DrawRect(FLinearColor(0.0f, 0.0f, 0.0f, 0.5f), Left, LineY + 38.0f, BarWidth, 6.0f);
		DrawRect(Plain, Left, LineY + 38.0f, BarWidth * Generator->GetStartProgress(), 6.0f);
	}
}

void AWhiteoutHUD::DrawBody(const AWhiteoutCharacter& Person)
{
	const UWhiteoutConditionComponent& Condition = Person.GetCondition();
	const Whiteout::EColdStage Stage = Condition.GetStage();
	if (Stage == Whiteout::EColdStage::Normal)
	{
		return; // пока всё хорошо, экран пуст
	}
	const FLinearColor StageColor = Stage >= Whiteout::EColdStage::Moderate ? Danger : Warning;
	DrawCentered(DescribeStage(Stage), Canvas->ClipY * 0.86f, StageColor, 1.3f);
	DrawCentered(DescribeCause(Condition.GetCause()), Canvas->ClipY * 0.86f + 30.0f, Plain, 1.1f);
}

void AWhiteoutHUD::DrawDebug(const AWhiteoutCharacter& Person)
{
	const AWhiteoutGameState* State = GetWorld()->GetGameState<AWhiteoutGameState>();
	if (!State)
	{
		return;
	}
	const Whiteout::FWeatherSample Now = State->GetWeather().Sample();
	const UWhiteoutConditionComponent& Condition = Person.GetCondition();
	const AWhiteoutShelter* Shelter = AWhiteoutShelter::FindAt(*GetWorld(), Person.GetActorLocation());

	TArray<FString> Lines;
	Lines.Add(FString::Printf(TEXT("Погода %d | ветер %.1f м/с | видимость %.0f м | воздух %.0f °C, ощущается %.0f °C"),
		static_cast<int32>(State->GetWeather().GetState().To), Now.WindMs, Now.VisibilityM, Now.AirTempC, Now.WindChillC));
	Lines.Add(FString::Printf(TEXT("Тело %.2f °C | дрожь %.0f%% | скорость %.0f%% | руки %.0f%% | влажность %.0f%% | обморожение %.0f%% | силы %.0f%%"),
		Condition.GetCoreC(), Condition.GetShiver() * 100.0f, Condition.GetSpeedFactor() * 100.0f, Condition.GetHandFactor() * 100.0f,
		Condition.GetWetness() * 100.0f, Condition.GetFrostbite() * 100.0f, Condition.GetEnergy() * 100.0f));
	Lines.Add(Shelter ? FString::Printf(TEXT("Помещение %.1f °C"), Shelter->GetTempC()) : FString(TEXT("Улица")));
	Lines.Add(FString::Printf(TEXT("Груз %.0f из %.0f кг"), State->GetItems().GetCarriedKg(Person.GetParticipantId()), UWhiteoutItemComponent::CarryLimitKg));
	for (const APlayerState* Participant : State->PlayerArray)
	{
		if (Participant)
		{
			Lines.Add(FString::Printf(TEXT("%s | пинг %.0f мс"), *Participant->GetPlayerName(), Participant->GetPingInMilliseconds()));
		}
	}

	float LineY = 24.0f;
	for (const FString& Line : Lines)
	{
		DrawText(Line, Plain, 24.0f, LineY, GEngine->GetMediumFont(), 1.0f);
		LineY += 20.0f;
	}
}

#include "Weather/WhiteoutWeatherComponent.h"

#include "Engine/World.h"
#include "Game/WhiteoutGameState.h"
#include "GameFramework/GameStateBase.h"
#include "HAL/IConsoleManager.h"
#include "Net/UnrealNetwork.h"
#include "TimerManager.h"
#include "Whiteout.h"

static FAutoConsoleCommandWithWorldAndArgs WhiteoutWeatherCommand(
	TEXT("whiteout.Weather"),
	TEXT("whiteout.Weather <0-6> [transition seconds]. 0 calm frost, 1 light snow, 2 moderate wind, 3 strong wind, 4 blizzard, 5 extreme blizzard, 6 lull. Host only."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(World);
		if (!Weather || Args.IsEmpty() || World->GetNetMode() == NM_Client)
		{
			UE_LOG(LogWhiteout, Warning, TEXT("whiteout.Weather: run it on the host as 'whiteout.Weather 4 20'"));
			return;
		}
		const int32 Kind = FMath::Clamp(FCString::Atoi(*Args[0]), 0, Whiteout::WeatherCount - 1);
		const float Seconds = Args.Num() > 1 ? FCString::Atof(*Args[1]) : 15.0f;
		Weather->RunProgram({});
		Weather->ChangeWeather(static_cast<Whiteout::EWeather>(Kind), Seconds);
	}));

UWhiteoutWeatherComponent::UWhiteoutWeatherComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	SetIsReplicatedByDefault(true);
}

void UWhiteoutWeatherComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(UWhiteoutWeatherComponent, Net);
}

UWhiteoutWeatherComponent* UWhiteoutWeatherComponent::Find(const UWorld* World)
{
	const AWhiteoutGameState* GameState = World ? World->GetGameState<AWhiteoutGameState>() : nullptr;
	return GameState ? &GameState->GetWeather() : nullptr;
}

void UWhiteoutWeatherComponent::SetWeather(Whiteout::EWeather Kind, float BaseTempC, float HeadingDeg, uint32 Seed)
{
	Current = Whiteout::MakeWeather(Kind, BaseTempC, HeadingDeg, Seed);
	Publish();
}

void UWhiteoutWeatherComponent::ChangeWeather(Whiteout::EWeather Kind, float TransitionSeconds)
{
	Current = Whiteout::BeginTransition(Current, Kind, GetServerTime(), TransitionSeconds);
	Publish();
	UE_LOG(LogWhiteout, Log, TEXT("Weather -> %d over %.0f s"), static_cast<int32>(Kind), TransitionSeconds);
}

void UWhiteoutWeatherComponent::RunProgram(const TArray<FWhiteoutWeatherStep>& Steps)
{
	Program = Steps;
	ProgramIndex = 0;
	GetWorld()->GetTimerManager().ClearTimer(ProgramTimer);
	if (!Program.IsEmpty())
	{
		NextStep();
	}
}

void UWhiteoutWeatherComponent::NextStep()
{
	const FWhiteoutWeatherStep Step = Program[ProgramIndex];
	ProgramIndex = (ProgramIndex + 1) % Program.Num();
	ChangeWeather(Step.Kind, Step.TransitionSeconds);
	GetWorld()->GetTimerManager().SetTimer(ProgramTimer, this, &UWhiteoutWeatherComponent::NextStep, FMath::Max(1.0f, Step.TransitionSeconds + Step.HoldSeconds), false);
}

double UWhiteoutWeatherComponent::GetServerTime() const
{
	const AGameStateBase* GameState = Cast<AGameStateBase>(GetOwner());
	return GameState ? GameState->GetServerWorldTimeSeconds() : 0.0;
}

void UWhiteoutWeatherComponent::Publish()
{
	Net.StartTime = Current.StartTime;
	Net.FromWindMs = Current.From.WindMs;
	Net.FromGustFraction = Current.From.GustFraction;
	Net.FromSnowfall = Current.From.Snowfall;
	Net.FromDrift = Current.From.Drift;
	Net.FromVisibilityM = Current.From.VisibilityM;
	Net.FromTempOffsetC = Current.From.TempOffsetC;
	Net.Duration = Current.Duration;
	Net.BaseTempC = Current.BaseTempC;
	Net.HeadingDeg = Current.HeadingDeg;
	Net.Seed = Current.Seed;
	Net.To = static_cast<uint8>(Current.To);
}

void UWhiteoutWeatherComponent::OnRep_Net()
{
	Current.StartTime = Net.StartTime;
	Current.From.WindMs = Net.FromWindMs;
	Current.From.GustFraction = Net.FromGustFraction;
	Current.From.Snowfall = Net.FromSnowfall;
	Current.From.Drift = Net.FromDrift;
	Current.From.VisibilityM = Net.FromVisibilityM;
	Current.From.TempOffsetC = Net.FromTempOffsetC;
	Current.Duration = Net.Duration;
	Current.BaseTempC = Net.BaseTempC;
	Current.HeadingDeg = Net.HeadingDeg;
	Current.Seed = Net.Seed;
	Current.To = static_cast<Whiteout::EWeather>(Net.To);
}

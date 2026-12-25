#include "Prototype/WhiteoutProbeSubsystem.h"

#include "Character/WhiteoutCharacter.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/NetDriver.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Game/WhiteoutGameState.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Interaction/WhiteoutInteractionComponent.h"
#include "Items/WhiteoutItemComponent.h"
#include "Misc/CommandLine.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Online/WhiteoutSessionSubsystem.h"
#include "Serialization/JsonWriter.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "Whiteout.h"
#include "World/WhiteoutDoor.h"
#include "World/WhiteoutGenerator.h"
#include "World/WhiteoutPickup.h"
#include "World/WhiteoutShelter.h"

namespace
{
	// Сценарий в секундах от начала миссии по серверным часам.
	constexpr double DoorAt = 10.0;
	constexpr double FuelCanAt = 20.0;
	constexpr double RefuelAt = 30.0;
	constexpr double StartAt = 33.0;
	constexpr double ReleaseAt = 46.0;
	constexpr double LeaveAt = 48.0;
	constexpr double ReportAt = 64.0;

	/** Сколько вышедший ждёт перед возвращением. */
	constexpr double AwaySeconds = 4.0;

	/** Хост закрывается последним, чтобы не оборвать остальных. */
	constexpr double HostLingersSeconds = 8.0;

	/** Дольше этого не ждём, даже если ничего не началось. */
	constexpr double GiveUpSeconds = 240.0;

	// Погода в эти моменты миссии должна совпасть у всех до последнего знака.
	constexpr double WeatherMoments[] = { 5.0, 25.0, 45.0, 60.0 };

	const TCHAR* ToString(EWhiteoutInteractResult Result)
	{
		switch (Result)
		{
		case EWhiteoutInteractResult::Done: return TEXT("Done");
		case EWhiteoutInteractResult::HoldStarted: return TEXT("HoldStarted");
		case EWhiteoutInteractResult::AlreadyDone: return TEXT("AlreadyDone");
		case EWhiteoutInteractResult::TooFar: return TEXT("TooFar");
		case EWhiteoutInteractResult::NotPossible: return TEXT("NotPossible");
		case EWhiteoutInteractResult::TooHeavy: return TEXT("TooHeavy");
		}
		return TEXT("Unknown");
	}

	template <typename ActorType>
	ActorType* FindOne(const UWorld* World)
	{
		TActorIterator<ActorType> It(World);
		return It ? *It : nullptr;
	}
}

bool UWhiteoutProbeSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	FString Path;
	return FParse::Value(FCommandLine::Get(), TEXT("WhiteoutProbe="), Path) && Super::ShouldCreateSubsystem(Outer);
}

void UWhiteoutProbeSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	FParse::Value(FCommandLine::Get(), TEXT("WhiteoutProbe="), ReportPath);
	FParse::Value(FCommandLine::Get(), TEXT("WhiteoutProbeRejoin="), RejoinAddress);
	LaunchedAt = FPlatformTime::Seconds();
	Ticker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &UWhiteoutProbeSubsystem::Advance));
}

void UWhiteoutProbeSubsystem::Deinitialize()
{
	FTSTicker::GetCoreTicker().RemoveTicker(Ticker);
	Super::Deinitialize();
}

bool UWhiteoutProbeSubsystem::Advance(float DeltaSeconds)
{
	const double Now = FPlatformTime::Seconds();
	const UWorld* World = GetGameInstance()->GetWorld();
	APlayerController* Human = GetGameInstance()->GetFirstLocalPlayerController();
	if (!World || !Human)
	{
		return true;
	}

	if (Step == EStep::Exit)
	{
		if (Now - ReportedAt > (bWasHost ? HostLingersSeconds : 1.0))
		{
			Finish();
		}
		return true;
	}
	if (Now - LaunchedAt > GiveUpSeconds)
	{
		WriteReport(World->GetGameState<AWhiteoutGameState>(), TEXT("The scenario did not finish in time"));
		Finish();
		return true;
	}
	if (Step == EStep::Return)
	{
		if (Now - LeftAt > AwaySeconds)
		{
			Step = EStep::Report;
			Human->ClientTravel(RejoinAddress + TEXT("?Token=") + UWhiteoutSessionSubsystem::GetReconnectToken(), TRAVEL_Absolute);
		}
		return true;
	}

	const AWhiteoutGameState* State = World->GetGameState<AWhiteoutGameState>();
	AWhiteoutCharacter* Person = Human->GetPawn<AWhiteoutCharacter>();
	if (State && Person && State->GetMissionStartTime() > 0.0 && Person->GetParticipantId() != 0)
	{
		WorsenNetwork(*Human);
		Play(*State, *Person, State->GetServerWorldTimeSeconds() - State->GetMissionStartTime());
	}
	return true;
}

void UWhiteoutProbeSubsystem::WorsenNetwork(APlayerController& Human)
{
	if (bNetworkWorsened)
	{
		return;
	}
	// Настройка живёт в соединении, поэтому после возвращения её нужно включить заново.
	bNetworkWorsened = true;
	int32 LagMs = 0;
	int32 LossPercent = 0;
	FParse::Value(FCommandLine::Get(), TEXT("WhiteoutLag="), LagMs);
	FParse::Value(FCommandLine::Get(), TEXT("WhiteoutLoss="), LossPercent);
	if (LagMs > 0)
	{
		Human.ConsoleCommand(FString::Printf(TEXT("NetEmulation.PktLag %d"), LagMs));
	}
	if (LossPercent > 0)
	{
		Human.ConsoleCommand(FString::Printf(TEXT("NetEmulation.PktLoss %d"), LossPercent));
	}
}

void UWhiteoutProbeSubsystem::Play(const AWhiteoutGameState& State, AWhiteoutCharacter& Person, double MissionTime)
{
	CollectAnswer(Person);
	bWasHost = Person.HasAuthority();

	const UWorld* World = Person.GetWorld();
	AWhiteoutDoor* Door = FindOne<AWhiteoutDoor>(World);
	AWhiteoutPickup* FuelCan = FindOne<AWhiteoutPickup>(World);
	AWhiteoutGenerator* Generator = FindOne<AWhiteoutGenerator>(World);
	const uint32 MyId = Person.GetParticipantId();

	switch (Step)
	{
	case EStep::Door:
		if (Door)
		{
			WalkTo(Person, *Door, 180.0f, 195.0f);
		}
		if (MissionTime >= DoorAt)
		{
			// Все видят дверь закрытой и жмут одновременно. Открыться она должна ровно один раз.
			Ask(Person, Door && !Door->IsOpen() ? Door : nullptr, TEXT("door"));
			Step = EStep::FuelCan;
		}
		break;

	case EStep::FuelCan:
		if (FuelCan)
		{
			WalkTo(Person, *FuelCan, 90.0f, 170.0f);
		}
		if (MissionTime >= FuelCanAt)
		{
			Ask(Person, FuelCan, TEXT("can"));
			Step = EStep::Refuel;
		}
		break;

	case EStep::Refuel:
		if (Generator)
		{
			WalkTo(Person, *Generator, 250.0f, 185.0f);
		}
		if (MissionTime >= RefuelAt)
		{
			if (State.GetItems().FindHeld(MyId, EWhiteoutItem::FuelCan))
			{
				Ask(Person, Generator, TEXT("refuel"));
			}
			Step = EStep::StartGenerator;
		}
		break;

	case EStep::StartGenerator:
		if (MissionTime >= StartAt)
		{
			Ask(Person, Generator, TEXT("start"));
			Step = EStep::Release;
		}
		break;

	case EStep::Release:
		if (MissionTime >= ReleaseAt)
		{
			Person.GetInteraction().Release();
			Step = RejoinAddress.IsEmpty() ? EStep::Report : EStep::Leave;
		}
		break;

	case EStep::Leave:
		if (MissionTime >= LeaveAt)
		{
			Before.ParticipantId = MyId;
			Before.Place = Person.GetActorLocation();
			Before.CoreC = Person.GetCondition().GetCoreC();
			bRejoined = true;
			bNetworkWorsened = false;
			LeftAt = FPlatformTime::Seconds();
			Step = EStep::Return;
			UE_LOG(LogWhiteout, Log, TEXT("Probe: leaving to test reconnection"));
			Person.GetController<APlayerController>()->ConsoleCommand(TEXT("disconnect"));
		}
		break;

	case EStep::Report:
		if (MissionTime >= ReportAt)
		{
			WriteReport(&State, TEXT(""));
			ReportedAt = FPlatformTime::Seconds();
			Step = EStep::Exit;
		}
		break;

	case EStep::Return:
	case EStep::Exit:
		break;
	}
}

void UWhiteoutProbeSubsystem::WalkTo(AWhiteoutCharacter& Person, const AActor& Target, float SideDeg, float DistanceCm) const
{
	const IWhiteoutInteractable* Interactable = Cast<IWhiteoutInteractable>(&Target);
	if (!Interactable)
	{
		return;
	}
	// Участники встают полукругом, чтобы не толкаться: у каждого своё место.
	const float Place = static_cast<float>((Person.GetParticipantId() - 1) % 6) - 2.5f;
	const FVector Side = FRotator(0.0f, SideDeg + Place * 25.0f, 0.0f).Vector();
	const FVector Path = Interactable->GetInteractionPoint() + Side * DistanceCm - Person.GetActorLocation();
	if (Path.Size2D() > 15.0)
	{
		Person.AddMovementInput(Path.GetSafeNormal2D(), 1.0f);
	}
}

void UWhiteoutProbeSubsystem::Ask(AWhiteoutCharacter& Person, AActor* Target, const TCHAR* StepName)
{
	if (!Target)
	{
		// Кто-то успел раньше, и мы это уже увидели: просить не о чем.
		Answers.Add({ StepName, EWhiteoutInteractResult::AlreadyDone, 0.0f });
		return;
	}
	WaitingFor = StepName;
	AskedAt = FPlatformTime::Seconds();
	AnswerSeenAt = Person.GetInteraction().GetLastResultTime();
	Person.GetInteraction().Request(*Target);
}

void UWhiteoutProbeSubsystem::CollectAnswer(const AWhiteoutCharacter& Person)
{
	const UWhiteoutInteractionComponent& Hands = Person.GetInteraction();
	if (!WaitingFor.IsEmpty() && Hands.GetLastResultTime() != AnswerSeenAt)
	{
		Answers.Add({ WaitingFor, Hands.GetLastResult(), static_cast<float>((FPlatformTime::Seconds() - AskedAt) * 1000.0) });
		WaitingFor.Reset();
	}
}

void UWhiteoutProbeSubsystem::WriteReport(const AWhiteoutGameState* State, const TCHAR* Problem) const
{
	const UWorld* World = GetGameInstance()->GetWorld();
	const APlayerController* Human = GetGameInstance()->GetFirstLocalPlayerController();
	const AWhiteoutCharacter* Me = Human ? Human->GetPawn<AWhiteoutCharacter>() : nullptr;

	FString Text;
	const TSharedRef<TJsonWriter<>> Json = TJsonWriterFactory<>::Create(&Text);
	Json->WriteObjectStart();
	Json->WriteValue(TEXT("problem"), FString(Problem));
	Json->WriteValue(TEXT("role"), FString(bWasHost ? TEXT("host") : TEXT("client")));
	Json->WriteValue(TEXT("participant"), Me ? static_cast<int64>(Me->GetParticipantId()) : 0);

	Json->WriteArrayStart(TEXT("answers"));
	for (const FAnswer& Answer : Answers)
	{
		Json->WriteObjectStart();
		Json->WriteValue(TEXT("step"), Answer.Step);
		Json->WriteValue(TEXT("result"), FString(ToString(Answer.Result)));
		Json->WriteValue(TEXT("delayMs"), Answer.DelayMs);
		Json->WriteObjectEnd();
	}
	Json->WriteArrayEnd();

	if (State)
	{
		// Разница между серверными часами и часами компьютера: у всех копий она должна быть одинаковой.
		const double UtcSeconds = (FDateTime::UtcNow() - FDateTime(2026, 1, 1)).GetTotalSeconds();
		Json->WriteValue(TEXT("clock"), State->GetServerWorldTimeSeconds() - UtcSeconds);
		Json->WriteValue(TEXT("missionSeconds"), State->GetServerWorldTimeSeconds() - State->GetMissionStartTime());

		Json->WriteArrayStart(TEXT("weather"));
		for (const double Moment : WeatherMoments)
		{
			const Whiteout::FWeatherSample Sample = State->GetWeather().SampleAt(State->GetMissionStartTime() + Moment);
			Json->WriteObjectStart();
			Json->WriteValue(TEXT("windMs"), Sample.WindMs);
			Json->WriteValue(TEXT("visibilityM"), Sample.VisibilityM);
			Json->WriteValue(TEXT("airC"), Sample.AirTempC);
			Json->WriteObjectEnd();
		}
		Json->WriteArrayEnd();

		Json->WriteArrayStart(TEXT("items"));
		for (const FWhiteoutItemEntry& Entry : State->GetItems().GetEntries())
		{
			Json->WriteObjectStart();
			Json->WriteValue(TEXT("id"), static_cast<int64>(Entry.Id));
			Json->WriteValue(TEXT("count"), static_cast<int32>(Entry.Count));
			Json->WriteValue(TEXT("holderKind"), static_cast<int32>(Entry.HolderKind));
			Json->WriteValue(TEXT("holder"), static_cast<int64>(Entry.HolderId));
			Json->WriteObjectEnd();
		}
		Json->WriteArrayEnd();
	}

	if (const UNetDriver* Driver = World->GetNetDriver())
	{
		Json->WriteValue(TEXT("receivedBytes"), static_cast<int64>(Driver->InTotalBytes));
		Json->WriteValue(TEXT("sentBytes"), static_cast<int64>(Driver->OutTotalBytes));
	}

	if (const AWhiteoutDoor* Door = FindOne<AWhiteoutDoor>(World))
	{
		Json->WriteValue(TEXT("doorMoves"), static_cast<int32>(Door->GetMoves()));
	}
	if (const AWhiteoutGenerator* Generator = FindOne<AWhiteoutGenerator>(World))
	{
		Json->WriteValue(TEXT("generatorRunning"), Generator->IsRunning());
		Json->WriteValue(TEXT("generatorFuel"), Generator->GetFuelFraction());
	}
	if (const AWhiteoutShelter* Shelter = FindOne<AWhiteoutShelter>(World))
	{
		Json->WriteValue(TEXT("roomC"), Shelter->GetTempC());
	}

	Json->WriteArrayStart(TEXT("people"));
	for (TActorIterator<AWhiteoutCharacter> It(World); It; ++It)
	{
		const FVector Place = It->GetActorLocation();
		Json->WriteObjectStart();
		Json->WriteValue(TEXT("participant"), static_cast<int64>(It->GetParticipantId()));
		Json->WriteValue(TEXT("x"), Place.X);
		Json->WriteValue(TEXT("y"), Place.Y);
		Json->WriteValue(TEXT("z"), Place.Z);
		Json->WriteValue(TEXT("coreC"), It->GetCondition().GetCoreC());
		Json->WriteObjectEnd();
	}
	Json->WriteArrayEnd();

	if (bRejoined)
	{
		Json->WriteObjectStart(TEXT("before"));
		Json->WriteValue(TEXT("participant"), static_cast<int64>(Before.ParticipantId));
		Json->WriteValue(TEXT("x"), Before.Place.X);
		Json->WriteValue(TEXT("y"), Before.Place.Y);
		Json->WriteValue(TEXT("coreC"), Before.CoreC);
		Json->WriteObjectEnd();
	}
	Json->WriteObjectEnd();
	Json->Close();

	const bool bSaved = FFileHelper::SaveStringToFile(Text, *ReportPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	UE_LOG(LogWhiteout, Log, TEXT("Probe report %s: %s"), bSaved ? TEXT("saved") : TEXT("NOT SAVED"), *ReportPath);
}

void UWhiteoutProbeSubsystem::Finish() const
{
	FPlatformMisc::RequestExit(false);
}

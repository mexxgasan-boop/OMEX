#pragma once

#include "Containers/Ticker.h"
#include "CoreMinimal.h"
#include "Interaction/WhiteoutInteractable.h"
#include "Subsystems/GameInstanceSubsystem.h"

#include "WhiteoutProbeSubsystem.generated.h"

class APlayerController;
class AWhiteoutCharacter;
class AWhiteoutGameState;

/**
 * Автоматическая проверка сети. Включается ключом командной строки и в обычной игре не создаётся.
 *
 * Каждая копия игры сама ведёт своего персонажа по одному сценарию: все одновременно нажимают
 * на дверь, хватают одну канистру, заправляют и вместе заводят генератор. Потом каждая записывает,
 * что она видит у себя. Tools/Windows/50-NetworkTest.ps1 запускает копии и сравнивает записи.
 *
 *   -WhiteoutProbe=<файл.json>        куда записать результат
 *   -WhiteoutProbeRejoin=<адрес>      выйти посреди игры и вернуться по этому адресу
 *   -WhiteoutLag=<мс> -WhiteoutLoss=<%>   изобразить плохую сеть
 */
UCLASS()
class UWhiteoutProbeSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

private:
	enum class EStep : uint8
	{
		Door,
		FuelCan,
		Refuel,
		StartGenerator,
		Release,
		Leave,
		Return,
		Report,
		Exit,
	};

	struct FAnswer
	{
		FString Step;
		EWhiteoutInteractResult Result = EWhiteoutInteractResult::Done;
		float DelayMs = 0.0f;
	};

	/** Каким участник был до отключения: после возвращения всё должно совпасть. */
	struct FBefore
	{
		uint32 ParticipantId = 0;
		FVector Place = FVector::ZeroVector;
		float CoreC = 0.0f;
	};

	bool Advance(float DeltaSeconds);
	void WorsenNetwork(APlayerController& Human);
	void Play(const AWhiteoutGameState& State, AWhiteoutCharacter& Person, double MissionTime);
	void WalkTo(AWhiteoutCharacter& Person, const AActor& Target, float SideDeg, float DistanceCm) const;
	void Ask(AWhiteoutCharacter& Person, AActor* Target, const TCHAR* StepName);
	void CollectAnswer(const AWhiteoutCharacter& Person);
	void WriteReport(const AWhiteoutGameState* State, const TCHAR* Problem) const;
	void Finish() const;

	FString ReportPath;
	FString RejoinAddress;
	FTSTicker::FDelegateHandle Ticker;

	EStep Step = EStep::Door;
	double LaunchedAt = 0.0;
	double LeftAt = 0.0;
	double ReportedAt = 0.0;
	bool bWasHost = false;
	bool bNetworkWorsened = false;

	FString WaitingFor;
	double AnswerSeenAt = 0.0;
	double AskedAt = 0.0;
	TArray<FAnswer> Answers;
	FBefore Before;
	bool bRejoined = false;
};

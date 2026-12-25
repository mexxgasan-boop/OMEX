#include "World/WhiteoutTracksSubsystem.h"

#include "Components/PrimitiveComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Game/WhiteoutSettings.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Stats/Stats.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "Whiteout.h"

namespace
{
	constexpr int32 MapPixels = 2048;
	constexpr double WindowCm = 2560.0; // 1,25 см на точку
	constexpr double PixelsPerCm = MapPixels / WindowCm;

	// Окно сдвигается крупными шагами, кратными размеру точки: следы при этом не дрожат.
	constexpr double WindowStepCm = 320.0;

	// Длина и ширина рисунка подошвы вместе с прозрачными полями.
	const FVector2D FootprintCm(34.0, 17.0);
}

const FName UWhiteoutTracksSubsystem::GroundTag(TEXT("SnowGround"));

bool UWhiteoutTracksSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	return !IsRunningDedicatedServer() && Super::ShouldCreateSubsystem(Outer);
}

bool UWhiteoutTracksSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UWhiteoutTracksSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UWhiteoutTracksSubsystem, STATGROUP_Tickables);
}

void UWhiteoutTracksSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	for (TActorIterator<AActor> It(&InWorld); It; ++It)
	{
		if (!It->ActorHasTag(GroundTag))
		{
			continue;
		}
		TInlineComponentArray<UPrimitiveComponent*> Parts(*It);
		for (UPrimitiveComponent* Part : Parts)
		{
			AddGround(*Part);
		}
	}
}

void UWhiteoutTracksSubsystem::AddGround(UPrimitiveComponent& Ground)
{
	if (!Map)
	{
		Footprint = UWhiteoutSettings::Load(UWhiteoutSettings::Get().FootprintMask);
		if (!Footprint)
		{
			UE_LOG(LogWhiteout, Warning, TEXT("Footprint mask not found: snow tracks are off"));
			return;
		}
		Map = UKismetRenderingLibrary::CreateRenderTarget2D(this, MapPixels, MapPixels, RTF_R8, FLinearColor::Black);
	}
	for (int32 Slot = 0; Slot < Ground.GetNumMaterials(); ++Slot)
	{
		if (UMaterialInstanceDynamic* Material = Ground.CreateDynamicMaterialInstance(Slot))
		{
			Material->SetTextureParameterValue(TEXT("TracksMap"), Map);
			Grounds.Add(Material);
		}
	}
	bWindowPlaced = false; // новая поверхность ещё не знает, где окно
}

void UWhiteoutTracksSubsystem::AddTrack(const FVector& Place, float YawDeg, float DepthCm, bool bLeft)
{
	Whiteout::FTrack Track;
	Track.X = Place.X;
	Track.Y = Place.Y;
	Track.YawDeg = YawDeg;
	Track.DepthCm = DepthCm;
	Track.bLeft = bLeft;
	Tracks.Add(Track);
}

void UWhiteoutTracksSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	if (!Map)
	{
		return;
	}
	Whiteout::FWeatherSample Now;
	if (const UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(GetWorld()))
	{
		Now = Weather->Sample();
	}
	const bool bChanged = Tracks.Advance(DeltaTime, Now.Snowfall, Now.Drift);
	const bool bMoved = FollowViewer();
	if (bChanged || bMoved)
	{
		Redraw();
	}
}

bool UWhiteoutTracksSubsystem::FollowViewer()
{
	const APlayerController* Viewer = GetWorld()->GetFirstPlayerController();
	if (!Viewer)
	{
		return false;
	}
	FVector Eye;
	FRotator EyeRotation;
	Viewer->GetPlayerViewPoint(Eye, EyeRotation);

	const FVector2D Offset = FVector2D(Eye) - WindowCenter;
	if (bWindowPlaced && FMath::Abs(Offset.X) < WindowStepCm && FMath::Abs(Offset.Y) < WindowStepCm)
	{
		return false;
	}
	bWindowPlaced = true;
	WindowCenter = FVector2D(FMath::GridSnap(Eye.X, WindowStepCm), FMath::GridSnap(Eye.Y, WindowStepCm));
	const FLinearColor Window(static_cast<float>(WindowCenter.X), static_cast<float>(WindowCenter.Y), static_cast<float>(WindowCm), 0.0f);
	for (UMaterialInstanceDynamic* Ground : Grounds)
	{
		Ground->SetVectorParameterValue(TEXT("TracksWindow"), Window);
	}
	return true;
}

void UWhiteoutTracksSubsystem::Redraw()
{
	UKismetRenderingLibrary::ClearRenderTarget2D(this, Map, FLinearColor::Black);

	UCanvas* Drawing = nullptr;
	FVector2D DrawingSize;
	FDrawToRenderTargetContext Context;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(this, Map, Drawing, DrawingSize, Context);
	if (!Drawing)
	{
		return;
	}
	const FVector2D Size = FootprintCm * PixelsPerCm;
	const double Reach = WindowCm * 0.5 + FootprintCm.X;
	for (const Whiteout::FTrack& Track : Tracks.Tracks())
	{
		const FVector2D Offset = FVector2D(Track.X, Track.Y) - WindowCenter;
		if (FMath::Abs(Offset.X) > Reach || FMath::Abs(Offset.Y) > Reach)
		{
			continue;
		}
		const FVector2D Corner = (Offset + FVector2D(WindowCm * 0.5, WindowCm * 0.5)) * PixelsPerCm - Size * 0.5;
		const float Depth = FMath::Clamp(Track.DepthCm / FullDepthCm, 0.0f, 1.0f) * (1.0f - Track.Fill);
		// Рисунок один, для правой ноги; левая — его зеркальное отражение.
		const FVector2D From(0.0, Track.bLeft ? 1.0 : 0.0);
		const FVector2D Extent(1.0, Track.bLeft ? -1.0 : 1.0);
		Drawing->K2_DrawTexture(Footprint, Corner, Size, From, Extent, FLinearColor(Depth, Depth, Depth), BLEND_Additive, Track.YawDeg, FVector2D(0.5, 0.5));
	}
	UKismetRenderingLibrary::EndDrawCanvasToRenderTarget(this, Context);
}

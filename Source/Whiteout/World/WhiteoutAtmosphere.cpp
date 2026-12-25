#include "World/WhiteoutAtmosphere.h"

#include "CollisionQueryParams.h"
#include "Components/AudioComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SceneComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/HitResult.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundBase.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "World/WhiteoutShelter.h"

namespace
{
	/**
	 * Плотность тумана, при которой на расстоянии видимости остаётся 2% контраста (закон Кошмидера).
	 * Движок считает пропускание как 2^(-плотность / 1000 * путь в см), отсюда log2(50) * 10.
	 */
	float FogDensityFor(float VisibilityM)
	{
		return 56.4f / FMath::Max(VisibilityM, 1.0f);
	}

	/** Пределы экспозиции. В проектах без расширенного диапазона движок ждёт кд/м² вместо EV100. */
	float ExposureLimit(float Ev100)
	{
		const IConsoleVariable* Extended = IConsoleManager::Get().FindConsoleVariable(TEXT("r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange"));
		return Extended && Extended->GetInt() == 0 ? FMath::Pow(2.0f, Ev100 - 3.0f) : Ev100;
	}

	constexpr float OpenAirHz = 18000.0f;
}

AWhiteoutAtmosphere::AWhiteoutAtmosphere()
{
	PrimaryActorTick.bCanEverTick = true;

	Base = CreateDefaultSubobject<USceneComponent>(TEXT("Base"));
	SetRootComponent(Base);

	Moon = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Moon"));
	Moon->SetupAttachment(Base);
	Moon->SetMobility(EComponentMobility::Movable);
	Moon->SetRelativeRotation(FRotator(-24.0f, 140.0f, 0.0f));
	Moon->Intensity = MoonLux;
	Moon->LightSourceAngle = 0.53f;
	Moon->bUseTemperature = true;
	Moon->Temperature = 7200.0f;
	Moon->bAtmosphereSunLight = true;

	Sky = CreateDefaultSubobject<USkyAtmosphereComponent>(TEXT("Sky"));
	Sky->SetupAttachment(Base);

	SkyLight = CreateDefaultSubobject<USkyLightComponent>(TEXT("SkyLight"));
	SkyLight->SetupAttachment(Base);
	SkyLight->SetMobility(EComponentMobility::Movable);
	SkyLight->bRealTimeCapture = true;

	Fog = CreateDefaultSubobject<UExponentialHeightFogComponent>(TEXT("Fog"));
	Fog->SetupAttachment(Base);
	Fog->FogDensity = FogDensityFor(300.0f);
	Fog->FogHeightFalloff = 0.02f; // вдвое реже на каждые 500 м высоты
	Fog->bEnableVolumetricFog = true;
	Fog->VolumetricFogDistance = 6000.0f;
	Fog->VolumetricFogScatteringDistribution = 0.35f;

	Exposure = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Exposure"));
	Exposure->SetupAttachment(Base);
	Exposure->bUnbound = true;
	Exposure->Settings.bOverride_AutoExposureMinBrightness = true;
	Exposure->Settings.bOverride_AutoExposureMaxBrightness = true;
	Exposure->Settings.bOverride_AutoExposureBias = true;
	Exposure->Settings.AutoExposureBias = -0.4f; // ночь должна оставаться ночью

	SnowfallCloud = AddCloud(TEXT("SnowfallCloud"));
	DriftCloud = AddCloud(TEXT("DriftCloud"));
	Snowfall.BoxCm = FVector(2400.0f, 2400.0f, 1400.0f);
	Drift.BoxCm = FVector(3200.0f, 3200.0f, 130.0f);

	WindLow = AddLoop(TEXT("WindLow"));
	WindBody = AddLoop(TEXT("WindBody"));
	WindHowl = AddLoop(TEXT("WindHowl"));
	SnowHiss = AddLoop(TEXT("SnowHiss"));
	RoomTone = AddLoop(TEXT("RoomTone"));
}

UStaticMeshComponent* AWhiteoutAtmosphere::AddCloud(const TCHAR* CloudName)
{
	UStaticMeshComponent* Cloud = CreateDefaultSubobject<UStaticMeshComponent>(CloudName);
	Cloud->SetupAttachment(Base);
	Cloud->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	Cloud->SetCastShadow(false);
	return Cloud;
}

UAudioComponent* AWhiteoutAtmosphere::AddLoop(const TCHAR* LoopName)
{
	UAudioComponent* Loop = CreateDefaultSubobject<UAudioComponent>(LoopName);
	Loop->SetupAttachment(Base);
	Loop->bAutoActivate = false;
	return Loop;
}

void AWhiteoutAtmosphere::BeginPlay()
{
	Super::BeginPlay();
	if (GetNetMode() == NM_DedicatedServer)
	{
		SetActorTickEnabled(false);
		return;
	}
	Exposure->Settings.AutoExposureMinBrightness = ExposureLimit(-1.0f);
	Exposure->Settings.AutoExposureMaxBrightness = ExposureLimit(5.0f);

	const UWhiteoutSettings& Settings = UWhiteoutSettings::Get();
	UStaticMesh* Flakes = UWhiteoutSettings::Load(Settings.SnowfieldMesh);
	UMaterialInterface* FlakeMaterial = UWhiteoutSettings::Load(Settings.SnowfieldMaterial);
	if (Flakes && FlakeMaterial)
	{
		SnowfallCloud->SetStaticMesh(Flakes);
		DriftCloud->SetStaticMesh(Flakes);
		SnowfallMaterial = SnowfallCloud->CreateDynamicMaterialInstance(0, FlakeMaterial);
		DriftMaterial = DriftCloud->CreateDynamicMaterialInstance(0, FlakeMaterial);
		SnowfallMaterial->SetScalarParameterValue(TEXT("FlakeSize"), 0.9f);
		DriftMaterial->SetScalarParameterValue(TEXT("FlakeSize"), 0.6f);
	}

	WindLow->SetSound(UWhiteoutSettings::Load(Settings.WindLow));
	WindBody->SetSound(UWhiteoutSettings::Load(Settings.WindBody));
	WindHowl->SetSound(UWhiteoutSettings::Load(Settings.WindHowl));
	SnowHiss->SetSound(UWhiteoutSettings::Load(Settings.SnowHiss));
	RoomTone->SetSound(UWhiteoutSettings::Load(Settings.RoomTone));
}

void AWhiteoutAtmosphere::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const APlayerController* Viewer = GetWorld()->GetFirstPlayerController();
	const UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(GetWorld());
	if (!Viewer || !Weather)
	{
		return;
	}
	FVector Eye;
	FRotator EyeRotation;
	Viewer->GetPlayerViewPoint(Eye, EyeRotation);
	const AWhiteoutShelter* Shelter = AWhiteoutShelter::FindAt(*GetWorld(), Eye);
	Indoor = FMath::FInterpTo(Indoor, Shelter ? 1.0f : 0.0f, DeltaSeconds, 3.0f);

	FHitResult Ground;
	if (GetWorld()->LineTraceSingleByChannel(Ground, Eye, Eye - FVector(0.0f, 0.0f, 3000.0f), ECC_WorldStatic))
	{
		GroundZ = FMath::FInterpTo(GroundZ, static_cast<float>(Ground.ImpactPoint.Z), DeltaSeconds, 4.0f);
	}

	const Whiteout::FWeatherSample Now = Weather->Sample();
	UpdateAir(Now);
	UpdateSound(Now, Shelter);

	const FVector WindCms = FRotator(0.0f, Now.HeadingDeg, 0.0f).Vector() * (Now.WindMs * 100.0f);
	const float Outside = 1.0f - Indoor;
	UpdateFlurry(Snowfall, *SnowfallCloud, SnowfallMaterial, Eye, WindCms * 0.85f - FVector(0.0f, 0.0f, 110.0f), Now.Snowfall * Outside, DeltaSeconds);
	const FVector Low(Eye.X, Eye.Y, GroundZ + Drift.BoxCm.Z * 0.5f);
	UpdateFlurry(Drift, *DriftCloud, DriftMaterial, Low, WindCms * 0.7f, Now.Drift * Outside, DeltaSeconds);
}

void AWhiteoutAtmosphere::UpdateAir(const Whiteout::FWeatherSample& Now)
{
	// Чем гуще метель, тем меньше сквозь неё видно луну.
	const float Clear = FMath::GetMappedRangeValueClamped(FVector2f(40.0f, 2000.0f), FVector2f(0.05f, 1.0f), Now.VisibilityM);
	Moon->SetIntensity(MoonLux * Clear);

	Fog->SetFogDensity(FogDensityFor(Now.VisibilityM));
	Fog->SetFogInscatteringColor(MistColor * FMath::Lerp(0.55f, 1.0f, Clear));
	// Туман один на весь мир, поэтому внутри дома убираем его вблизи камеры: иначе метель шла бы и в комнате.
	Fog->SetStartDistance(FMath::Lerp(0.0f, 700.0f, Indoor));
	Fog->SetVolumetricFogExtinctionScale(FMath::Lerp(1.0f, 0.05f, Indoor));
}

void AWhiteoutAtmosphere::UpdateFlurry(FFlurry& Flurry, UStaticMeshComponent& Cloud, UMaterialInstanceDynamic* Material, const FVector& Center, const FVector& VelocityCms, float Amount, float DeltaSeconds)
{
	Cloud.SetVisibility(Material && Amount > 0.01f);
	if (!Material)
	{
		return;
	}
	const FVector Path = Flurry.Flow + VelocityCms * DeltaSeconds / Flurry.BoxCm;
	Flurry.Flow = FVector(FMath::Frac(Path.X), FMath::Frac(Path.Y), FMath::Frac(Path.Z));
	Cloud.SetWorldLocation(Center);
	Material->SetScalarParameterValue(TEXT("Amount"), Amount);
	Material->SetVectorParameterValue(TEXT("BoxSize"), FLinearColor(Flurry.BoxCm));
	Material->SetVectorParameterValue(TEXT("Flow"), FLinearColor(Flurry.Flow));
	Material->SetVectorParameterValue(TEXT("Velocity"), FLinearColor(VelocityCms));
}

void AWhiteoutAtmosphere::UpdateSound(const Whiteout::FWeatherSample& Now, const AWhiteoutShelter* Shelter)
{
	const float Force = FMath::Clamp(Now.WindMs / 30.0f, 0.0f, 1.2f);
	const float Howl = FMath::SmoothStep(9.0f, 26.0f, Now.WindMs);
	const float Hiss = Now.Drift * FMath::SmoothStep(4.0f, 20.0f, Now.WindMs);

	// Стены гасят шум и срезают верх; открытая дверь впускает часть звука обратно.
	const bool bDoorOpen = Shelter && Shelter->GetDraftMs(20.0f) > 0.0f;
	const float WallGain = FMath::Lerp(1.0f, bDoorOpen ? 0.6f : 0.3f, Indoor);
	const float WallHz = FMath::Lerp(OpenAirHz, bDoorOpen ? 2600.0f : 420.0f, Indoor);

	SetLoop(*WindLow, (0.15f + 0.85f * Force) * FMath::Lerp(1.0f, 0.75f, Indoor), WallHz);
	SetLoop(*WindBody, FMath::Pow(Force, 1.3f) * WallGain, WallHz);
	SetLoop(*WindHowl, 0.8f * Howl * FMath::Lerp(1.0f, 0.55f, Indoor), WallHz * 1.6f); // воет в трубе и щелях
	SetLoop(*SnowHiss, 0.6f * Hiss * WallGain, WallHz);
	SetLoop(*RoomTone, 0.5f * Indoor, OpenAirHz);
}

void AWhiteoutAtmosphere::SetLoop(UAudioComponent& Loop, float Volume, float LowPassHz)
{
	if (!Loop.GetSound())
	{
		return;
	}
	if (Volume < 0.005f)
	{
		Loop.Stop();
		return;
	}
	Loop.SetVolumeMultiplier(Volume);
	Loop.SetLowPassFilterEnabled(LowPassHz < OpenAirHz * 0.95f);
	Loop.SetLowPassFilterFrequency(LowPassHz);
	if (!Loop.IsPlaying())
	{
		Loop.Play();
	}
}

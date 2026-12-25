#include "Game/WhiteoutSettings.h"

#include "Animation/AnimInstance.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundBase.h"

namespace
{
	/** "/Whiteout/Audio/SW_Wind" -> "/Whiteout/Audio/SW_Wind.SW_Wind" */
	FSoftObjectPath AssetPath(const FString& Package, const TCHAR* Suffix = TEXT(""))
	{
		return FSoftObjectPath(Package + TEXT(".") + FPackageName::GetShortName(Package) + Suffix);
	}

	template <typename AssetType>
	void Point(TSoftObjectPtr<AssetType>& Target, const TCHAR* Package)
	{
		Target = TSoftObjectPtr<AssetType>(AssetPath(Package));
	}
}

UWhiteoutSettings::UWhiteoutSettings()
{
	Point(CharacterMesh, TEXT("/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"));
	CharacterAnim = TSoftClassPtr<UAnimInstance>(AssetPath(TEXT("/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"), TEXT("_C")));

	Point(WindLow, TEXT("/Whiteout/Audio/Wind/SW_Wind_Low"));
	Point(WindBody, TEXT("/Whiteout/Audio/Wind/SW_Wind_Body"));
	Point(WindHowl, TEXT("/Whiteout/Audio/Wind/SW_Wind_Howl"));
	Point(SnowHiss, TEXT("/Whiteout/Audio/Wind/SW_Snow_Hiss"));
	Point(DoorMesh, TEXT("/Whiteout/Station/SM_Door"));
	Point(GeneratorMesh, TEXT("/Whiteout/Station/SM_Generator"));
	Point(LampMesh, TEXT("/Whiteout/Station/SM_Lamp"));
	Point(FuelCanMesh, TEXT("/Whiteout/Station/SM_Fuel_Can"));
	Point(RoomTone, TEXT("/Whiteout/Audio/Station/SW_Room_Tone"));
	Point(GeneratorLoop, TEXT("/Whiteout/Audio/Station/SW_Generator_Loop"));
	Point(DoorOpen, TEXT("/Whiteout/Audio/Station/SW_Door_Open"));
	Point(DoorClose, TEXT("/Whiteout/Audio/Station/SW_Door_Close"));

	for (int32 Index = 1; Index <= 6; ++Index)
	{
		StepsSnow.Emplace(AssetPath(FString::Printf(TEXT("/Whiteout/Audio/Steps/SW_Step_Snow_%02d"), Index)));
	}
	for (int32 Index = 1; Index <= 4; ++Index)
	{
		StepsMetal.Emplace(AssetPath(FString::Printf(TEXT("/Whiteout/Audio/Steps/SW_Step_Metal_%02d"), Index)));
	}

	Point(SnowGroundMaterial, TEXT("/Whiteout/Snow/M_Snow_Ground"));
	Point(FootprintMask, TEXT("/Whiteout/Snow/T_Footprint"));
	Point(SnowfieldMesh, TEXT("/Whiteout/Weather/SM_Snowfield"));
	Point(SnowfieldMaterial, TEXT("/Whiteout/Weather/M_Snowfield"));
}

void UWhiteoutSettings::UseMesh(UStaticMeshComponent& Target, const TSoftObjectPtr<UStaticMesh>& Path)
{
	if (UStaticMesh* Mesh = Load(Path))
	{
		Target.SetStaticMesh(Mesh);
		Target.SetRelativeTransform(FTransform::Identity);
	}
}

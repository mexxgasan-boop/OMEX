#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "Misc/PackageName.h"
#include "UObject/SoftObjectPtr.h"

#include "WhiteoutSettings.generated.h"

class UAnimInstance;
class UMaterialInterface;
class USkeletalMesh;
class USoundBase;
class UStaticMesh;
class UStaticMeshComponent;
class UTexture2D;

/**
 * Пути к ассетам. Значения по умолчанию заданы в коде, поэтому настройки проекта менять не нужно;
 * при желании их можно переопределить в «Настройки проекта → Game → WHITEOUT».
 */
UCLASS(Config = Game, DefaultConfig, meta = (DisplayName = "WHITEOUT"))
class WHITEOUT_API UWhiteoutSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	UWhiteoutSettings();

	virtual FName GetCategoryName() const override { return FName(TEXT("Game")); }

	static const UWhiteoutSettings& Get() { return *GetDefault<UWhiteoutSettings>(); }

	/** Загружает ассет или возвращает nullptr, если его ещё не создали: у каждого места есть запасной вариант. */
	template <typename AssetType>
	static AssetType* Load(const TSoftObjectPtr<AssetType>& Path)
	{
		const FString Package = Path.ToSoftObjectPath().GetLongPackageName();
		return !Package.IsEmpty() && FPackageName::DoesPackageExist(Package) ? Path.LoadSynchronous() : nullptr;
	}

	/**
	 * Меняет заглушку из стандартных фигур движка на настоящую модель, если она уже создана.
	 * Начало координат модели совпадает с началом родительского компонента.
	 */
	static void UseMesh(UStaticMeshComponent& Target, const TSoftObjectPtr<UStaticMesh>& Path);

	/** Временный персонаж: манекен Epic из шаблона «От третьего лица». */
	UPROPERTY(Config, EditAnywhere, Category = "Character")
	TSoftObjectPtr<USkeletalMesh> CharacterMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Character")
	TSoftClassPtr<UAnimInstance> CharacterAnim;

	UPROPERTY(Config, EditAnywhere, Category = "Wind")
	TSoftObjectPtr<USoundBase> WindLow;

	UPROPERTY(Config, EditAnywhere, Category = "Wind")
	TSoftObjectPtr<USoundBase> WindBody;

	UPROPERTY(Config, EditAnywhere, Category = "Wind")
	TSoftObjectPtr<USoundBase> WindHowl;

	UPROPERTY(Config, EditAnywhere, Category = "Wind")
	TSoftObjectPtr<USoundBase> SnowHiss;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<UStaticMesh> DoorMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<UStaticMesh> GeneratorMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<UStaticMesh> LampMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<UStaticMesh> FuelCanMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<USoundBase> RoomTone;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<USoundBase> GeneratorLoop;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<USoundBase> DoorOpen;

	UPROPERTY(Config, EditAnywhere, Category = "Station")
	TSoftObjectPtr<USoundBase> DoorClose;

	UPROPERTY(Config, EditAnywhere, Category = "Steps")
	TArray<TSoftObjectPtr<USoundBase>> StepsSnow;

	UPROPERTY(Config, EditAnywhere, Category = "Steps")
	TArray<TSoftObjectPtr<USoundBase>> StepsMetal;

	/** Снежная поверхность с картой следов (см. UWhiteoutTracksSubsystem). */
	UPROPERTY(Config, EditAnywhere, Category = "Snow")
	TSoftObjectPtr<UMaterialInterface> SnowGroundMaterial;

	/** Отпечаток подошвы: белое — вдавлено. Носок смотрит в сторону +X. */
	UPROPERTY(Config, EditAnywhere, Category = "Snow")
	TSoftObjectPtr<UTexture2D> FootprintMask;

	/** Облако хлопьев, которое следует за камерой. */
	UPROPERTY(Config, EditAnywhere, Category = "Snow")
	TSoftObjectPtr<UStaticMesh> SnowfieldMesh;

	UPROPERTY(Config, EditAnywhere, Category = "Snow")
	TSoftObjectPtr<UMaterialInterface> SnowfieldMaterial;
};

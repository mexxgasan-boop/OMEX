#pragma once

#include "WhiteoutCore/Api.h"

#include <cstdint>

namespace Whiteout
{
	/**
	 * Тепловая модель человека: два узла (ядро и кожа) по Гагге плюс кисти рук.
	 * Физика настоящая, ускорено только время: реальное переохлаждение занимает часы,
	 * а миссия длится 15-30 минут.
	 */

	/** Во сколько раз тепловые процессы идут быстрее реальных. */
	inline constexpr float DefaultThermalTimeScale = 14.0f;

	/** Уровень нагрузки в метах: 1 мет — покой, 58,2 Вт/м². */
	namespace Activity
	{
		inline constexpr float Rest = 1.0f;       // сидит, лежит
		inline constexpr float LightWork = 2.0f;  // стоит, работает руками
		inline constexpr float Walk = 3.2f;       // идёт по снегу
		inline constexpr float HardWork = 5.5f;   // бежит, тащит груз
	}

	struct FClothing
	{
		float Clo = 1.0f;       // теплоизоляция: 1 clo — городской костюм, 4+ — полярный комплект
		float Windproof = 0.2f; // 0..1
		float GloveClo = 0.0f;  // 0 — голые руки, 4 — полярные рукавицы
	};

	/** Типовые комплекты; числа — отправная точка для баланса. */
	namespace Outfit
	{
		inline constexpr FClothing Indoor{ 1.0f, 0.15f, 0.0f };     // свитер и брюки
		inline constexpr FClothing Work{ 2.2f, 0.60f, 1.0f };       // рабочая куртка, тонкие перчатки
		inline constexpr FClothing Expedition{ 4.2f, 0.92f, 4.0f }; // полярный комплект, рукавицы
	}

	struct FThermalEnvironment
	{
		float AirTempC = 20.0f;
		float WindMs = 0.0f;
		float RadiantW = 0.0f; // тепло от печи, костра, другого человека, Вт
		float Snowfall = 0.0f; // 0..1, намокание одежды от снега
	};

	struct FThermalBody
	{
		float CoreC = 37.0f;
		float SkinC = 33.7f;
		float HandsC = 32.0f;
		float Wetness = 0.0f;   // влажность одежды, 0..1
		float Frostbite = 0.0f; // обморожение кистей, 0..1
		float Energy = 1.0f;    // запас сил, 0..1: тратится на движение и дрожь, восполняется едой
	};

	enum class EColdStage : std::uint8_t
	{
		Normal = 0,   // всё в порядке
		Chilled = 1,  // мёрзнет: пар, лёгкая дрожь — первое предупреждение
		Mild = 2,     // сильная дрожь, руки слушаются хуже
		Moderate = 3, // походка сбивается, движения замедлены
		Severe = 4,   // падает, нужна помощь товарища или укрытие
	};

	/** Главная причина потери тепла: её озвучивает персонаж и показывает интерфейс. */
	enum class EColdCause : std::uint8_t
	{
		None = 0,
		AirTemperature = 1,
		Wind = 2,
		WetClothes = 3,
		ThinClothes = 4,
		Idle = 5,
		Exhausted = 6, // нет сил даже дрожать: нужно поесть
	};

	struct FThermalReport
	{
		EColdStage Stage = EColdStage::Normal;
		EColdCause Cause = EColdCause::None;
		float NetHeatW = 0.0f;    // баланс: минус — остывает
		float Shiver = 0.0f;      // 0..1, для анимации и звука
		float SpeedFactor = 1.0f; // множитель скорости ходьбы
		float HandFactor = 1.0f;  // множитель скорости работы руками
	};

	WHITEOUTCORE_API EColdStage StageFromCore(float CoreC);

	/**
	 * Шаг модели на DeltaSeconds игрового времени. Устойчива при любом шаге:
	 * длинный интервал внутри делится на короткие.
	 */
	WHITEOUTCORE_API FThermalReport StepThermal(
		FThermalBody& Body,
		const FThermalEnvironment& Environment,
		const FClothing& Clothing,
		float ActivityMet,
		float DeltaSeconds,
		float TimeScale = DefaultThermalTimeScale);
}

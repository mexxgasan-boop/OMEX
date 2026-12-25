#include "WhiteoutCore/Room.h"

#include <algorithm>
#include <cmath>

namespace Whiteout
{
	namespace
	{
		constexpr float AirHeatJPerM3K = 1300.0f;
		// Мебель, обшивка и оборудование держат в несколько раз больше тепла, чем сам воздух.
		constexpr float FurnitureFactor = 4.0f;

		float LossPerK(const FRoom& Room, const FRoomConditions& Conditions)
		{
			// Через открытый проём воздух меняется за счёт тяги и ветра.
			const float ExchangeMs = 0.25f + 0.06f * std::max(Conditions.WindMs, 0.0f);
			return Room.WallLossWPerK + AirHeatJPerM3K * std::max(Conditions.OpenDoorAreaM2, 0.0f) * ExchangeMs * 0.35f;
		}

		/** Температура, к которой пришло бы помещение, если бы отопление грело без термостата. */
		float UnlimitedTarget(const FRoom& Room, const FRoomConditions& Conditions)
		{
			return Conditions.OutsideC + std::max(Conditions.HeaterW, 0.0f) / LossPerK(Room, Conditions);
		}
	}

	float FRoom::Equilibrium(const FRoomConditions& Conditions) const
	{
		return std::min(UnlimitedTarget(*this, Conditions), std::max(Conditions.ThermostatC, Conditions.OutsideC));
	}

	void FRoom::Step(const FRoomConditions& Conditions, float DeltaSeconds, float TimeScale)
	{
		const float Capacity = VolumeM3 * AirHeatJPerM3K * FurnitureFactor;
		const float Rate = LossPerK(*this, Conditions) / Capacity;
		const float Elapsed = std::max(DeltaSeconds, 0.0f) * std::max(TimeScale, 0.0f);
		const float Decay = std::exp(-Rate * Elapsed);

		// Точное решение линейного уравнения: устойчиво при любом шаге.
		const float Heated = UnlimitedTarget(*this, Conditions) + (TempC - UnlimitedTarget(*this, Conditions)) * Decay;
		const float Unheated = Conditions.OutsideC + (TempC - Conditions.OutsideC) * Decay;

		// Термостат останавливает нагрев на заданной температуре, но не охлаждает комнату.
		const float Limit = std::max(Conditions.ThermostatC, Unheated);
		TempC = std::min(Heated, Limit);
	}
}

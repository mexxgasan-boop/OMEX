using UnrealBuildTool;

// Сборка для Steam: лобби, приглашения и соединение через сеть Valve.
// Настройки берутся из Config/Custom/Steam и накладываются поверх обычных.
public class WhiteoutSteamTarget : WhiteoutTarget
{
	public WhiteoutSteamTarget(TargetInfo Target) : base(Target)
	{
		CustomConfig = "Steam";
		EnablePlugins.AddRange(new string[] { "OnlineSubsystemSteam", "SteamSockets" });
	}
}

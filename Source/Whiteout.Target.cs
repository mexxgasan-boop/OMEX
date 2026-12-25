using UnrealBuildTool;

// Обычная сборка игры. Сетевая подсистема — Null: игра по локальной сети и по IP, Steam не нужен.
public class WhiteoutTarget : TargetRules
{
	public WhiteoutTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		// V8 обязателен для UE 5.9: с прежним значением запуск с -game останавливается
		// на модальном окне "Target Upgrade Required", и автоматические тесты зависают.
		DefaultBuildSettings = BuildSettingsVersion.V8;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
		ExtraModuleNames.AddRange(new string[] { "WhiteoutCore", "Whiteout" });
	}
}

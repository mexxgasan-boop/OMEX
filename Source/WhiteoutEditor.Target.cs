using UnrealBuildTool;

public class WhiteoutEditorTarget : TargetRules
{
	public WhiteoutEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V8;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
		ExtraModuleNames.AddRange(new string[] { "WhiteoutCore", "Whiteout" });
	}
}

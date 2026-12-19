using UnrealBuildTool;
public class A3PSEditorTarget : TargetRules {
 public A3PSEditorTarget(TargetInfo Target) : base(Target) {
  Type = TargetType.Editor;
  DefaultBuildSettings = BuildSettingsVersion.Latest;
  IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
  ExtraModuleNames.Add("A3PS");
 }
}

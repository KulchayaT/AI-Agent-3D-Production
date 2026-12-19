#include "StudioMode.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"
#include "Animation/SkeletalMeshActor.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/Light.h"
#include "GameFramework/PlayerController.h"
#include "HttpModule.h"
#include "Interfaces/IHttpRequest.h"
#include "Interfaces/IHttpResponse.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Widgets/SLeafWidget.h"
#include "Rendering/DrawElements.h"
#include "Engine/GameViewportClient.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/CoreStyle.h"
static const float LensDeg=70; // wide enough to keep all eight desks between the two panels
AStudioMode::AStudioMode(){DefaultPawnClass=nullptr; HUDClass=AStudioHUD::StaticClass();}
AStudioHUD::AStudioHUD(){PrimaryActorTick.bCanEverTick=true;}
void AStudioHUD::BeginPlay(){
 Super::BeginPlay();
 int32 Port=8532;FParse::Value(FCommandLine::Get(),TEXT("A3PSPort="),Port);Base=FString::Printf(TEXT("http://127.0.0.1:%d"),Port);FParse::Value(FCommandLine::Get(),TEXT("A3PSTab="),Tab);
 auto W=GetWorld();
 int MeshCount=0; SeatAnchors.Init(FTransform::Identity,8);
 for(TActorIterator<AStaticMeshActor> It(W);It;++It){
  if(!It->ActorHasTag(TEXT("A3PS_Office")))continue;
  MeshCount++;
  for(int i=1;i<8;++i)if(It->ActorHasTag(FName(*FString::Printf(TEXT("A3PS_Seat_%d"),i))))SeatAnchors[i]=It->GetActorTransform();
 }
 Modular=MeshCount>0;
 UE_LOG(LogTemp,Display,TEXT("A3PS Workshop: modular actors=%d"),MeshCount);
 if(!Modular)for(TActorIterator<AActor> It(W);It;++It){
  if(It->IsA<ASkeletalMeshActor>()||It->IsA<AStaticMeshActor>()||It->IsA<ALight>())It->SetActorHiddenInGame(true);
 }
 OfficeView=FParse::Param(FCommandLine::Get(),TEXT("OfficeView"));
 Room=W->SpawnActor<AActor>();auto Root=NewObject<USceneComponent>(Room);
 Room->SetRootComponent(Root);Root->RegisterComponent();
 Camera=W->SpawnActor<ACameraActor>();
 Camera->GetCameraComponent()->bConstrainAspectRatio=false;
 Camera->GetCameraComponent()->SetFieldOfView(LensDeg);
 Camera->SetActorLocationAndRotation(FVector(-1330,62,736),FRotator(-28.5,0,0));
 PlayerOwner->bAutoManageActiveCameraTarget=false;
 PlayerOwner->SetViewTarget(Camera);PlayerOwner->bShowMouseCursor=true;
 FInputModeGameAndUI Mode;Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);Mode.SetHideCursorDuringCapture(false); PlayerOwner->SetInputMode(Mode);
 Crew();if(!Modular)Scene();
 if(OfficeView)for(auto& P:People)if(P.Body)P.Body->SetVisibility(false);
}
void AStudioHUD::Crew(){
 auto Add=[&](float X,float Y,float Yaw,FString N,FString Task,FString Asset){
 FDesk P;P.P=FVector(X,Y,0);P.Yaw=Yaw;P.Name=N;P.Task=Task;P.Path=Asset;People.Add(P);};
 Add(-150,0,180,TEXT("Manager"),TEXT("Review brief"),TEXT("MG/Skm_MG"));
 FString Art=TEXT("ArtDirector/Skm_ArtDirector");FParse::Value(FCommandLine::Get(),TEXT("ArtRig="),Art);
 Add(138,-365,-43,TEXT("Art Director"),TEXT("Draw turnaround"),Art);
 Add(214,-157,-8,TEXT("Modeler A"),TEXT("Check proportions"),TEXT("MedelerA/Skm_MedelerA"));
 Add(214,92,6,TEXT("Modeler B"),TEXT("Shape quad mesh"),TEXT("MedelerB/Skm_ModelerB"));
 Add(133,286,39,TEXT("Modeler C"),TEXT("Unwrap UV"),TEXT("MedelerC/Skm_MedelerC"));
 Add(5,421,75,TEXT("Modeler D"),TEXT("Retarget rig"),TEXT("MedelerD/Skm_ModelerD"));
 Add(-220,-315,-28,TEXT("Tech Artist A"),TEXT("Import UE5"),TEXT("TAA/Skm_TAA"));
 Add(-243,304,30,TEXT("Tech Artist B"),TEXT("Profile scene"),TEXT("TAB/Skm_TAB"));
 for(int i=0;i<People.Num();i++){
 auto& P=People[i];
 if(i>0&&!SeatAnchors[i].Equals(FTransform::Identity)){
  P.Yaw=SeatAnchors[i].Rotator().Yaw-90;
  P.P=SeatAnchors[i].GetLocation()+FRotator(0,P.Yaw,0).Vector()*3.f;
 }
 const FString Path=TEXT("/Game/IS/Character/Skm_")+P.Path;
 if(i==1)UE_LOG(LogTemp,Display,TEXT("Art Director mesh: %s"),*Path);
 auto Mesh=LoadObject<USkeletalMesh>(nullptr,*Path);if(!Mesh)continue;
 auto M=NewObject<UPoseableMeshComponent>(Room);P.Body=M;
 M->SetSkinnedAssetAndUpdate(Mesh);M->RegisterComponent();M->SetCollisionEnabled(ECollisionEnabled::NoCollision);M->SetBoundsScale(2.f);
 P.Rest=Mesh->GetRefSkeleton().GetRefBonePose();
 const auto B=Mesh->GetBounds();P.Scale=(i==0?162.f:154.f)/(2*B.BoxExtent.Z);
 auto At=[&](FName N){return M->GetBoneLocationByName(N,EBoneSpaces::ComponentSpace);};
 P.Side=(At(TEXT("upperarm_r"))-At(TEXT("upperarm_l"))).GetSafeNormal2D();
 P.Front=FVector::CrossProduct(P.Side,FVector::UpVector);P.Face=P.Front.Rotation().Yaw;
 P.Offset=(i==0?-(B.Origin.Z-B.BoxExtent.Z)*P.Scale:59.f-At(TEXT("pelvis")).Z*P.Scale);
 P.Height=P.Offset+(B.Origin.Z+B.BoxExtent.Z)*P.Scale;
 UE_LOG(LogTemp,Display,TEXT("RIG %s boneCount=%d height %.1f offset %.1f front %.1f scale %.2f foot %s head %s"),*P.Name,P.Rest.Num(),P.Height,P.Offset,P.Face,P.Scale,*At(TEXT("ball_l")).ToString(),*At(TEXT("head")).ToString());
 Pose(i,0);
 }
}
/** Painted by Slate rather than the canvas, for sharp text at any window size. */
class SStudioPaint : public SLeafWidget {
public:
 struct FOp { bool Text; FVector2f P,S; FString V; FSlateFontInfo F; FLinearColor C; };
 SLATE_BEGIN_ARGS(SStudioPaint){} SLATE_END_ARGS()
 void Construct(const FArguments&){SetVisibility(EVisibility::HitTestInvisible);}
 TArray<FOp> Ops;
 virtual FVector2D ComputeDesiredSize(float) const override {return FVector2D::ZeroVector;}
 virtual bool ComputeVolatility() const override {return true;}
 virtual int32 OnPaint(const FPaintArgs&,const FGeometry& G,const FSlateRect&,FSlateWindowElementList& Out,int32 Layer,const FWidgetStyle&,bool) const override {
  const float K=1.f/FMath::Max(.01f,G.Scale);const FSlateBrush* Fill=FCoreStyle::Get().GetBrush("GenericWhiteBox");bool Last=false;
  for(const FOp& O:Ops){if(O.Text!=Last){Layer++;Last=O.Text;}const auto Where=G.ToPaintGeometry(O.S,FSlateLayoutTransform(K,O.P*K));
   if(O.Text)FSlateDrawElement::MakeText(Out,Layer,Where,O.V,O.F,ESlateDrawEffect::None,O.C);else FSlateDrawElement::MakeBox(Out,Layer,Where,Fill,ESlateDrawEffect::None,O.C);}
  return Layer;
 }
};
static const TCHAR* Titles[8]={TEXT("Project Manager"),TEXT("2D Art Director"),TEXT("3D Modeler A"),TEXT("3D Modeler B"),TEXT("3D Modeler C"),TEXT("3D Modeler D"),TEXT("Technical Artist A"),TEXT("Technical Artist B")};
static const TCHAR* Duties[8]={TEXT("Brief and delivery"),TEXT("Three-view concept"),TEXT("Reference check"),TEXT("Quad mesh"),TEXT("UV, textures and QA"),TEXT("Rig and animation"),TEXT("Export and file check"),TEXT("Performance budget")};
static const FLinearColor Shade(.008f,.01f,.017f,.95f),Card(.028f,.032f,.045f,1),Muted(.42f,.46f,.55f),White(.98f,.99f,1),Hot(1,.245f,.032f),Good(.16f,.85f,.58f),Warn(1,.62f,.08f),Bad(1,.12f,.08f);
static const float LeftW=372,RightW=452;
/** Leelawadee UI also draws Thai, in case a customer word has no English name. Windows ships it. */
FSlateFontInfo AStudioHUD::Face(float Px,bool Bold)const{
 static TSharedPtr<const FCompositeFont> Fonts[2];static bool Tried=false;
 if(!Tried){Tried=true;const TCHAR* Names[2]={TEXT("LeelawUI.ttf"),TEXT("LeelaUIb.ttf")};
  for(int i=0;i<2;i++){FString P=FPaths::Combine(FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")),TEXT("Fonts"),Names[i]);
   if(FPaths::FileExists(P))Fonts[i]=MakeShared<FStandaloneCompositeFont>(NAME_None,P,EFontHinting::Default,EFontLoadingPolicy::LazyLoad);}
  UE_LOG(LogTemp,Display,TEXT("A3PS font: %s"),Fonts[0]?TEXT("ready"):TEXT("missing, using the engine font"));}
 const float Size=FMath::Max(6.f,Px*UI*.75f);const auto& F=Fonts[Bold?1:0];
 return F?FSlateFontInfo(F,Size):FCoreStyle::GetDefaultFontStyle(Bold?"Bold":"Regular",Size);
}
float AStudioHUD::Wide(const FString& S,float Px,bool Bold)const{return FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(S,Face(Px,Bold)).X/UI;}
void AStudioHUD::Box(float X,float Y,float DX,float DY,FLinearColor C){if(Paint)Paint->Ops.Add({false,FVector2f(X*UI,Y*UI),FVector2f(DX*UI,FMath::Max(1.f,DY*UI)),FString(),FSlateFontInfo(),C});}
void AStudioHUD::Say(const FString& S,float X,float Y,FLinearColor C,float Px,bool Bold,int32 Align){
 const FString V=S.Replace(TEXT("\x200B"),TEXT(""));if(V.IsEmpty())return;if(Align)X-=Wide(V,Px,Bold)*(Align==1?.5f:1.f);
 if(Paint)Paint->Ops.Add({true,FVector2f(X*UI,Y*UI),FVector2f(4000,200),V,Face(Px,Bold),C});
}
/** The server marks word ends with zero-width spaces. */
const TArray<FString>& AStudioHUD::Wrap(const FString& S,float Width,float Px,bool Bold){
 if(Wraps.Num()>400)Wraps.Empty();const FString Key=FString::Printf(TEXT("%.0f|%.0f|%.3f|%d|"),Width,Px,UI,Bold)+S;if(auto* Old=Wraps.Find(Key))return *Old;
 TArray<FString> Words,Out;S.ParseIntoArray(Words,TEXT("\x200B"),true);FString Line;
 for(auto& W:Words){if(!Line.IsEmpty()&&Wide(Line+W,Px,Bold)>Width){Out.Add(Line.TrimEnd());Line=W.TrimStart();}else Line+=W;}
 if(!Line.IsEmpty())Out.Add(Line);return Wraps.Add(Key,Out);
}
FString AStudioHUD::Fit(const FString& S,float Width,float Px,bool Bold){
 const auto& L=Wrap(S,Width,Px,Bold);return L.Num()>1?L[0]+TEXT("…"):L.Num()?L[0]:FString();
}
bool AStudioHUD::Hover(float X,float Y,float DX,float DY)const{return Mouse.X>=X*UI&&Mouse.X<(X+DX)*UI&&Mouse.Y>=Y*UI&&Mouse.Y<(Y+DY)*UI;}
void AStudioHUD::Button(const FString& T,float X,float Y,float DX,float DY,const FString& Act,const FString& Arg,bool On,bool Main){
 const bool H=On&&Hover(X,Y,DX,DY);Box(X,Y,DX,DY,!On?FLinearColor(.02f,.022f,.03f,1):Main?(H?FLinearColor(1,.36f,.1f):Hot):H?FLinearColor(.12f,.13f,.17f,1):FLinearColor(.06f,.066f,.088f,1));
 Say(T,X+DX/2,Y+DY/2-13,On?White:FLinearColor(.2f,.22f,.27f),17.5f,Main,1);if(On)Hits.Add({X,Y,DX,DY,Act,Arg});
}
void AStudioHUD::Command(const FString& Act,const FString& Arg){
 if(Act==TEXT("tab")){Tab=FCString::Atoi(*Arg);Offset=0;return;}
 if(Act==TEXT("panel")){Panel=!Panel;return;}
 FString Id=Job;if(Act==TEXT("focus"))Id=Arg;if(Id.IsEmpty())return;
 auto R=FHttpModule::Get().CreateRequest();R->SetURL(Base+TEXT("/control"));R->SetVerb(TEXT("POST"));R->SetHeader(TEXT("Content-Type"),TEXT("application/json"));
 R->SetContentAsString(FString::Printf(TEXT("{\"id\":\"%s\",\"action\":\"%s\",\"mode\":\"%s\"}"),*Id,*Act,Act==TEXT("qatest")?*Arg:TEXT("")));
 const bool Quiet=Act==TEXT("focus")||Act==TEXT("next");
 R->OnProcessRequestComplete().BindWeakLambda(this,[this,Quiet](FHttpRequestPtr,FHttpResponsePtr V,bool OK){
  TSharedPtr<FJsonObject> O;if(OK&&V){auto Rd=TJsonReaderFactory<>::Create(V->GetContentAsString());FJsonSerializer::Deserialize(Rd,O);}
  FString M;if(!O)M=TEXT("The command did not go through");else if(!O->TryGetStringField(TEXT("error"),M)&&!Quiet)O->TryGetStringField(TEXT("message"),M);
  if(!M.IsEmpty()){Notice=M;NoticeAt=Clock;}LastPoll=-5;});
 R->ProcessRequest();
}
void AStudioHUD::Pull(){
 LastPoll=Clock;Pending=true;
 auto R=FHttpModule::Get().CreateRequest();R->SetURL(Base+TEXT("/monitor"));R->SetVerb(TEXT("GET"));R->SetTimeout(3);
 R->OnProcessRequestComplete().BindWeakLambda(this,[this](FHttpRequestPtr,FHttpResponsePtr V,bool OK){
  Pending=false;if(!OK||!V||V->GetResponseCode()!=200)return;
  TSharedPtr<FJsonObject> O;auto Reader=TJsonReaderFactory<>::Create(V->GetContentAsString());
  if(!FJsonSerializer::Deserialize(Reader,O)||!O||!O->HasField(TEXT("tasks"))||!O->HasField(TEXT("can")))return;
  LastOK=Clock;auto Str=[](const TSharedPtr<FJsonObject>& J,const TCHAR* K){FString S;J->TryGetStringField(K,S);return S;};auto Num=[](const TSharedPtr<FJsonObject>& J,const TCHAR* K){double D=0;J->TryGetNumberField(K,D);return D;};auto Flag=[](const TSharedPtr<FJsonObject>& J,const TCHAR* K){bool B=false;J->TryGetBoolField(K,B);return B;};
  auto Row=[&](const TSharedPtr<FJsonObject>& J){FTaskRow T;T.Id=Str(J,TEXT("id"));T.Title=Str(J,TEXT("title"));T.Stage=Str(J,TEXT("stage"));T.State=Str(J,TEXT("state"));T.Agent=FMath::Clamp((int)Num(J,TEXT("agent")),0,7);T.Percent=Num(J,TEXT("percent"));T.Pos=Num(J,TEXT("pos"));T.Seconds=Num(J,TEXT("seconds"));return T;};
  const FString Id=Str(O,TEXT("id"));if(Job!=Id){Offset=0;Inspect=-1;Auto=true;NextMove=0;Job=Id;}
  Online=Num(O,TEXT("online"));Working=Num(O,TEXT("working"));Queue=Num(O,TEXT("waiting"));Why=Str(O,TEXT("why"));
  const TSharedPtr<FJsonObject>* S=nullptr;Sel=O->TryGetObjectField(TEXT("sel"),S)&&S?Row(*S):FTaskRow();
  const int A=Sel.Agent;if(A!=Active&&Auto){NextMove=0;Stop=A;}Active=A;
  auto C=O->GetObjectField(TEXT("can"));CanRepair=Flag(C,TEXT("repair"));CanWaive=Flag(C,TEXT("waive"));CanResume=Flag(C,TEXT("resume"));CanPause=Flag(C,TEXT("pause"));CanTest=Flag(C,TEXT("test"));
  Tasks.Empty();for(auto& E:O->GetArrayField(TEXT("tasks")))Tasks.Add(Row(E->AsObject()));
  if(Shown!=Job){Shown=Job;const int At=Tasks.IndexOfByPredicate([&](const FTaskRow& X){return X.Id==Job;});if(At>=0&&(At<First||At>=First+7))First=FMath::Max(0,At-3);}
  int i=0;for(auto& E:O->GetArrayField(TEXT("agents"))){if(i>7)break;Doing[i].Empty();for(auto& X:E->AsObject()->GetArrayField(TEXT("running")))Doing[i].Add(X->AsString());Waits[i++]=E->AsObject()->GetArrayField(TEXT("queued")).Num();}
  Steps.Empty();for(auto& E:O->GetArrayField(TEXT("steps"))){auto J=E->AsObject();Steps.Add({Str(J,TEXT("id")),Str(J,TEXT("status")),Str(J,TEXT("note")),FMath::Clamp((int)Num(J,TEXT("agent")),0,7),(int)Num(J,TEXT("seconds"))});}
  Log.Empty();for(auto& E:O->GetArrayField(TEXT("log"))){auto J=E->AsObject();Log.Add({Str(J,TEXT("text")),Str(J,TEXT("step")),FMath::Clamp((int)Num(J,TEXT("a")),0,7),FMath::Clamp((int)Num(J,TEXT("to")),0,7)});}
  Metrics.Empty();Verdict.Empty();if(O->TryGetObjectField(TEXT("qa"),S)&&S){Verdict=Str(*S,TEXT("verdict"));Score=Num(*S,TEXT("score"));Attempt=Num(*S,TEXT("attempt"));for(auto& E:(*S)->GetArrayField(TEXT("metrics"))){auto J=E->AsObject();Metrics.Add({Str(J,TEXT("name")),Str(J,TEXT("op")),Num(J,TEXT("value")),Num(J,TEXT("limit")),Flag(J,TEXT("ok"))});}}
 });if(!R->ProcessRequest())Pending=false;
}
static FString Th(const FString& S){return S==TEXT("running")?TEXT("Working"):S==TEXT("queued")?TEXT("Queued"):S==TEXT("paused")?TEXT("Paused"):S==TEXT("customer")?TEXT("Waiting for customer"):S==TEXT("review")?TEXT("Needs review"):S==TEXT("failed")?TEXT("Failed"):S==TEXT("cancelled")?TEXT("Cancelled"):TEXT("Done");}
static FLinearColor Tone(const FString& S){return S==TEXT("running")?Hot:S==TEXT("queued")?Warn:S==TEXT("review")||S==TEXT("failed")?Bad:S==TEXT("done")?Good:Muted;}
static FString Figure(double V){return FMath::Abs(V-FMath::RoundToDouble(V))<1e-6?FString::FromInt((int)V):FString::SanitizeFloat(FMath::RoundToDouble(V*1000)/1000);}
void AStudioHUD::DrawHUD(){
 Super::DrawHUD();if(!FSlateApplication::IsInitialized())return;
 if(!Paint&&GEngine&&GEngine->GameViewport){Paint=SNew(SStudioPaint);GEngine->GameViewport->AddViewportWidgetContent(Paint.ToSharedRef(),10);}
 if(Paint)Paint->Ops.Reset();
 if(OfficeView||!Canvas||People.Num()!=8)return;
 UI=FMath::Min(Canvas->SizeX/1600.f,Canvas->SizeY/900.f);const float L=Canvas->SizeX/UI,T=Canvas->SizeY/UI;Hits.Reset();Canvas_W=Canvas->SizeX;
 {float X=-1,Y=-1;PlayerOwner->GetMousePosition(X,Y);Mouse={X,Y};}
 const bool Link=Clock-LastOK<5;const float R=Panel?L-RightW:L;
 // ---- people: who is doing which task
 Screen.SetNum(8);TArray<FVector4f> Used;
 for(int z=1;z<=8;z++){
  const int i=z%8;auto& A=People[i];FVector2D Pt;Screen[i]=FVector2D(-500,-500);if(Count&&i!=FMath::Max(0,Inspect))continue;
  if(!PlayerOwner->ProjectWorldLocationToScreen(A.P+FVector(0,0,A.Height+8),Pt))continue;Screen[i]=Pt+FVector2D(0,52*UI);
  const bool Busy=Link&&Doing[i].Num(),Mine=Busy&&Doing[i].Contains(Job),Focus=Mine||Inspect==i;TArray<TPair<FString,FLinearColor>> Rows;
  if(Link){for(auto& D:Doing[i]){const auto* Q=Tasks.FindByPredicate([&](const FTaskRow& X){return X.Id==D;});Rows.Emplace((D.Len()>12?D.Mid(0,7)+D.Mid(12):D.Left(7))+TEXT(" • ")+(Q?Q->Stage:TEXT("…")),D==Job?White:FLinearColor(.75f,.79f,.86f));}if(Waits[i])Rows.Emplace(FString::Printf(TEXT("%d in queue"),Waits[i]),Warn);}
  if(!Rows.Num())Rows.Emplace(Inspect==i?Duties[i]:Link?TEXT("Idle"):TEXT("Offline"),Muted);
  float BW=Wide(Titles[i],17,true);for(auto& Q:Rows)BW=FMath::Max(BW,Wide(Q.Key,16));BW+=24;const float BH=32+23*Rows.Num();
  float X=FMath::Clamp((float)Pt.X/UI,LeftW+8+BW/2,R-8-BW/2),Y=FMath::Max((float)Pt.Y/UI-BH-6,10.f);
  for(int Try=0;Try<9;Try++){bool Clear=true;for(auto& U:Used)if(X-BW/2<U.Z&&X+BW/2>U.X&&Y<U.W&&Y+BH>U.Y){Y=U.Y-BH-5;Clear=false;break;}if(Clear)break;}
  Y=FMath::Max(Y,10.f);Used.Add(FVector4f(X-BW/2,Y,X+BW/2,Y+BH));
  Box(X-BW/2,Y,BW,BH,Shade);Box(X-BW/2,Y,BW,3,Mine?Hot:Busy?Good:Inspect==i?White:FLinearColor(.12f,.13f,.17f));Say(Titles[i],X,Y+5,Focus?Hot:White,17,true,1);float Q=Y+28;for(auto& V:Rows){Say(V.Key,X,Q,V.Value,16,false,1);Q+=23;}
 }
 // ---- left: task board
 Box(0,0,LeftW,T,Shade);Box(0,0,5,T,Hot);Say(TEXT("A3PS"),22,12,Hot,32,true);Say(TEXT("Studio Monitor"),118,24,White,19);
 if(Link){Box(23,69,9,9,Good);Say(FString::Printf(TEXT("Online %d     Working %d     Queued %d"),Online,Working,Queue),40,60,White,17);}else{Box(23,69,9,9,Bad);Say(TEXT("No server. Open Start A3PS."),40,60,White,17);}
 Say(TEXT("All tasks"),22,96,White,21,true);Say(FString::Printf(TEXT("%d tasks"),Tasks.Num()),LeftW-18,100,Muted,16,false,2);
 const float RowH=76;const int Fits=FMath::Max(1,(int)((T-134-120)/RowH));First=FMath::Clamp(First,0,FMath::Max(0,Tasks.Num()-Fits));
 if(!Tasks.Num())Say(TEXT("No tasks yet. Waiting for a brief."),22,142,Muted,18);
 for(int n=0;n<Fits&&First+n<Tasks.Num();n++){
  const auto& A=Tasks[First+n];const float Y=134+n*RowH;const bool On=A.Id==Job,H=Hover(14,Y,LeftW-26,RowH-6);
  Box(14,Y,LeftW-26,RowH-6,On?FLinearColor(.16f,.05f,.018f,1):H?FLinearColor(.07f,.077f,.1f,1):Card);Box(14,Y,4,RowH-6,Tone(A.State));
  Say(A.Id,28,Y+3,On?Hot:White,18,true);Say(FString::Printf(TEXT("%d%%"),A.Percent),LeftW-22,Y+4,Muted,16,false,2);
  const bool Work=A.State==TEXT("running")||A.State==TEXT("queued");Say(Work?FString(Titles[A.Agent])+TEXT(" • ")+A.Stage:Th(A.State)+TEXT(" • ")+A.Stage,28,Y+25,Tone(A.State),16);if(A.State==TEXT("queued"))Say(FString::Printf(TEXT("Queue #%d"),A.Pos),LeftW-22,Y+25,Warn,16,false,2);
  Say(Fit(A.Title,LeftW-66,15),28,Y+46,Muted,15);Hits.Add({14,Y,LeftW-26,RowH-6,TEXT("focus"),A.Id});
 }
 float Y=T-112;Box(14,Y,LeftW-26,1,FLinearColor(.1f,.11f,.14f));
 for(const TCHAR* S:{TEXT("Tab  next task     P  pause / resume"),TEXT("C  side panel     + −  text size"),TEXT("WASD  walk     Space  auto walk"),TEXT("F  zoom     H  office view     Esc  quit")}){Say(S,22,Y+6,Muted,15.5f);Y+=25;}
 // ---- centre: the latest message in large type
 if(Log.Num()){
  const auto& M=Log.Last();const float X=LeftW+14,DX=R-X-14;const float Px=22*Zoom;const auto& W=Wrap(M.Text,DX-36,Px);const int Lines=FMath::Min(W.Num(),3);const float BH=44+Lines*Px*1.36f;
  Box(X,T-BH-14,DX,BH,Shade);Box(X,T-BH-14,4,BH,Hot);Say(FString(Titles[M.From])+(M.To!=M.From?FString(TEXT("  >  "))+Titles[M.To]:FString()),X+18,T-BH-7,Hot,18,true);for(int n=0;n<Lines;n++)Say(W[n],X+18,T-BH+21+n*Px*1.36f,White,Px);
 }
 if(Clock-NoticeAt<5&&!Notice.IsEmpty()){const auto& W=Wrap(Notice,560,19);const float X=(LeftW+R)/2;Box(X-300,14,600,18+W.Num()*28,FLinearColor(.2f,.06f,.02f,.97f));for(int n=0;n<W.Num();n++)Say(W[n],X,21+n*28,White,19,false,1);}
 if(!Panel)return;
 // ---- right: the selected task
 const float X=R+20,DX=RightW-38;Box(R,0,RightW,T,Shade);Box(R,0,1,T,FLinearColor(.12f,.13f,.17f));
 if(Job.IsEmpty()){Say(TEXT("Select a task on the left"),X,24,Muted,18);return;}
 Say(Job,X,12,Hot,24,true);Say(Fit(Sel.Title,DX,17),X,44,White,17);Say(Th(Sel.State)+TEXT(" • ")+Sel.Stage+(Sel.Pos?FString::Printf(TEXT(" • Queue #%d"),Sel.Pos):FString()),X,68,Tone(Sel.State),17);
 Button(Sel.State==TEXT("paused")?TEXT("Resume"):TEXT("Pause"),L-110,14,92,34,TEXT("pause"),TEXT(""),CanPause);
 const TCHAR* Tabs[3]={TEXT("Chat"),TEXT("Steps"),TEXT("QA")};for(int i=0;i<3;i++){const float TX=X+i*(DX/3);const bool H=Hover(TX,100,DX/3,36);Say(Tabs[i],TX+DX/6,103,Tab==i?White:H?White:Muted,18,Tab==i,1);Box(TX,136,DX/3-4,Tab==i?3:1,Tab==i?Hot:FLinearColor(.12f,.13f,.17f));Hits.Add({TX,100,DX/3,36,TEXT("tab"),FString::FromInt(i)});}
 float Top=150;
 if(!Why.IsEmpty()){
  const auto& W=Wrap(Why,DX-28,18);const float BH=44+W.Num()*26+46;Box(X,Top,DX,BH,FLinearColor(.13f,.02f,.014f,1));Box(X,Top,4,BH,Bad);Say(TEXT("Waiting for your decision"),X+14,Top+7,White,18,true);for(int n=0;n<W.Num();n++)Say(W[n],X+14,Top+34+n*26,White,18);
  const float BY=Top+BH-44;if(CanResume)Button(TEXT("Enter  Send back"),X+14,BY,190,34,TEXT("resume"),TEXT(""),true,true);else{Button(TEXT("R  Redo the UVs"),X+14,BY,188,34,TEXT("repair"),TEXT(""),CanRepair,true);Button(TEXT("V  Accept"),X+212,BY,140,34,TEXT("waive"),TEXT(""),CanWaive);}
  Top+=BH+12;
 }
 if(Tab==0){
  const float Px=20*Zoom,LH=Px*1.36f;float B=T-16;TArray<int32> Seen;for(int n=0;n<Log.Num();n++)if(Inspect<0||Log[n].From==Inspect||Log[n].To==Inspect)Seen.Add(n);Offset=FMath::Clamp(Offset,0,FMath::Max(0,Seen.Num()-1));
  if(Inspect>=0){Say(FString(TEXT("Only "))+Titles[Inspect]+TEXT("  (Space: show all)"),X,Top,Good,16);Top+=28;}
  if(!Seen.Num())Say(TEXT("No messages yet"),X,Top,Muted,18);
  for(int k=Seen.Num()-1-Offset;k>=0;k--){const auto& M=Log[Seen[k]];const auto& W=Wrap(M.Text,DX,Px);const float BH=30+W.Num()*LH;if(B-BH<Top)break;const float Yy=B-BH;Say(FString(Titles[M.From])+(M.To!=M.From?FString(TEXT(" > "))+Titles[M.To]:FString()),X,Yy,Hot,17,true);Say(M.Step,X+DX,Yy+2,Muted,14,false,2);for(int n=0;n<W.Num();n++)Say(W[n],X,Yy+25+n*LH,White,Px);B-=BH+13;}
 }else if(Tab==1){
  Say(TEXT("Step ID"),X,Top,Muted,16);Say(TEXT("Time"),X+DX,Top,Muted,16,false,2);float Yy=Top+28;const int Fit2=FMath::Max(1,(int)((T-Yy-20)/52));Offset=FMath::Clamp(Offset,0,FMath::Max(0,Steps.Num()-Fit2));
  for(int n=FMath::Max(0,Steps.Num()-Fit2-Offset);n<Steps.Num()-Offset&&Yy<T-50;n++){const auto& S=Steps[n];Box(X,Yy,DX,48,Card);Box(X,Yy,4,48,Tone(S.Status));Say(S.Id,X+14,Yy+2,White,18,true);Say(FString(Titles[S.Agent])+TEXT(" • ")+Th(S.Status),X+14,Yy+24,Muted,16);Say(FString::Printf(TEXT("%d s"),S.Seconds),X+DX-12,Yy+12,White,17,false,2);Yy+=52;}
 }else{
  float Yy=Top;if(Verdict.IsEmpty()){Say(TEXT("No QA result for this task yet"),X,Yy,Muted,18);Yy+=40;}
  else{const bool P=Verdict==TEXT("PASS");Say(FString::Printf(TEXT("%s  •  Round %d"),P?TEXT("Passed"):TEXT("Failed"),Attempt),X,Yy,P?Good:Bad,22,true);Say(FString::Printf(TEXT("%d / 100"),Score),X+DX,Yy,White,22,true,2);Yy+=38;
   for(auto& M:Metrics){Say(M.Name,X,Yy,White,17);Say(Figure(M.Value)+TEXT("  ")+M.Op+TEXT(" ")+Figure(M.Limit),X+DX,Yy,M.Ok?Good:Bad,17,false,2);Yy+=29;}Yy+=12;}
  Box(X,Yy,DX,1,FLinearColor(.12f,.13f,.17f));Say(TEXT("Test QA on this task"),X,Yy+12,White,20,true);Yy+=44;
  Say(TEXT("Runs on a copy. Customer files stay untouched."),X,Yy,Muted,16);Yy+=32;
  const TCHAR* Names[3]={TEXT("1   Normal check"),TEXT("2   Overlap UVs, team repairs"),TEXT("3   Overlap every round, human review")};const TCHAR* Modes[3]={TEXT("pass"),TEXT("repair"),TEXT("review")};
  for(int i=0;i<3;i++){Button(Names[i],X,Yy,DX,42,TEXT("qatest"),Modes[i],CanTest);Yy+=49;}
  Say(CanTest?TEXT("Select another task on the left."):TEXT("This task has no mesh to test yet."),X,Yy+2,Muted,16);
 }
}
void AStudioHUD::Tick(float D){
 Super::Tick(D);if(People.Num()!=8||!PlayerOwner)return;
 Clock+=D;if(!Pending&&Clock-LastPoll>.8)Pull();
 auto Down=[&](FKey Key){return PlayerOwner->IsInputKeyDown(Key);};
 auto Key=[&](FKey K){return PlayerOwner->WasInputKeyJustPressed(K);};
 if(Key(EKeys::Escape))PlayerOwner->ConsoleCommand(TEXT("quit"));
 if(Key(EKeys::Tab))Command(TEXT("next"));
 if(Key(EKeys::P))Command(TEXT("pause"));
 if(Key(EKeys::H)){
  OfficeView=!OfficeView;Count=0;Inspect=-1;
  for(auto& P:People)if(P.Body)P.Body->SetVisibility(!OfficeView);
 }
 if(Key(EKeys::F)&&!OfficeView)Count=1-Count;
 if(OfficeView){
  Camera->GetCameraComponent()->SetFieldOfView(48.26f);
  Camera->SetActorLocationAndRotation(FVector(-1240,0,555),FRotator(-19.78,0,0));
  if(!Shot&&Clock>5&&FParse::Param(FCommandLine::Get(),TEXT("StudioCheck"))){Shot=true;FScreenshotRequest::RequestScreenshot(true);}
  if(Clock>8&&Shot)PlayerOwner->ConsoleCommand(TEXT("quit"));
  return;
 }
 Camera->GetCameraComponent()->SetFieldOfView(LensDeg);
 FVector AimPos=Inspect>0?People[Inspect].P:Boss;
 FVector From=Count?(AimPos+FVector(-350,-48,214)):FVector(-1330,62,736);
 Camera->SetActorLocation(FMath::VInterpTo(Camera->GetActorLocation(),From,D,5.f));
 Camera->SetActorRotation(FMath::RInterpTo(Camera->GetActorRotation(),Count?FRotator(-16,0,0):FRotator(-28.5,0,0),D,5.f));
 if(Key(EKeys::R)&&CanRepair)Command(TEXT("repair"));
 if(Key(EKeys::V)&&CanWaive)Command(TEXT("waive"));
 if(Key(EKeys::Enter)&&CanResume)Command(TEXT("resume"));
 if(Key(EKeys::C))Panel=!Panel;
 if(Key(EKeys::Equals)||Key(EKeys::Add))Zoom=FMath::Min(1.6f,Zoom+.1f);
 if(Key(EKeys::Hyphen)||Key(EKeys::Subtract))Zoom=FMath::Max(.8f,Zoom-.1f);
 if(Panel&&Tab==2&&CanTest){if(Key(EKeys::One))Command(TEXT("qatest"),TEXT("pass"));if(Key(EKeys::Two))Command(TEXT("qatest"),TEXT("repair"));if(Key(EKeys::Three))Command(TEXT("qatest"),TEXT("review"));}
 if(Key(EKeys::SpaceBar)){Auto=true;Inspect=-1;NextMove=0;Stop=Active;}
 const bool OnBoard=Mouse.X>=0&&Mouse.X<LeftW*UI;
 if(Key(EKeys::MouseScrollUp)){if(OnBoard)First--;else Offset++;}
 if(Key(EKeys::MouseScrollDown)){if(OnBoard)First++;else Offset=FMath::Max(0,Offset-1);}
 float X=0,Y=0;bool Used=false,Click=Key(EKeys::LeftMouseButton)&&PlayerOwner->GetMousePosition(X,Y);
 if(!Clicked&&Clock>3&&FParse::Param(FCommandLine::Get(),TEXT("StudioCheck"))){Clicked=true;if(FParse::Value(FCommandLine::Get(),TEXT("ClickX="),X)&&FParse::Value(FCommandLine::Get(),TEXT("ClickY="),Y)){X*=UI;Y*=UI;Click=true;}} // automated check of one panel click
 if(Click){
  for(const FHit& H:Hits)if(X>=H.X*UI&&X<(H.X+H.W)*UI&&Y>=H.Y*UI&&Y<(H.Y+H.H)*UI){const FHit Hit=H;Command(Hit.Act,Hit.Arg);Used=true;break;}
  if(X<LeftW*UI||(Panel&&Canvas_W>0&&X>Canvas_W-RightW*UI))Used=true;
 }
 if(!Used&&Click&&Screen.Num()==8){
 double Best=118;int Nearest=-1;
 for(int i=0;i<8;i++){double Dist=FVector2D::Distance(Screen[i],{X,Y});if(Dist<Best){Nearest=i;Best=Dist;}}
 if(Nearest>=0){Inspect=Nearest;Auto=false;NextMove=0;Stop=Nearest;Offset=0;}
 }
 FVector Input((int)Down(EKeys::W)-(int)Down(EKeys::S),(int)Down(EKeys::D)-(int)Down(EKeys::A),0);
 FVector Stops[]={{-150,0,0},{70,-252,0},{98,-149,0},{95,79,0},{61,196,0},{-22,268,0},{-248,-184,0},{-253,162,0}};
 if(!Input.IsNearlyZero()){Inspect=-1;Auto=false;Goal=Boss+Input.GetSafeNormal()*35;NextMove=1e7;}
 else if(Clock>NextMove){
 if(Auto&&Job.IsEmpty())Stop=Clock<8?0:(int)((Clock-4)/6)%8;
 else if(Auto)Stop=Active;
 Goal=Stops[Stop];NextMove=Clock+5;
 }else if(NextMove>1e6)Goal=Boss;
 FVector Old=Boss;
 Boss=FMath::VInterpConstantTo(Boss,Goal,D,134);
 Boss.X=FMath::Clamp(Boss.X,-354.,124.);Boss.Y=FMath::Clamp(Boss.Y,-301.,301.);
 for(int i=1;i<8;i++){auto Delta=Boss-People[i].P;if(Delta.Size2D()<90)Boss=People[i].P+Delta.GetSafeNormal2D()*90;}
 if(Modular){
  for(const auto& Barrier:{FVector(-343,-162,85),FVector(-131,214,78)}){
   FVector Delta=Boss-FVector(Barrier.X,Barrier.Y,0);
   if(Delta.Size2D()<Barrier.Z)Boss+=Delta.GetSafeNormal2D()*(Barrier.Z-Delta.Size2D());
  }
 }
 auto Move=Boss-Old;float Dist=Move.Size2D();bool Walking=Dist>.025;
 float Target=Walking?Move.Rotation().Yaw:((Inspect>=0||Auto)&&Stop!=0?(People[Stop].P-Boss).Rotation().Yaw:180.f);
 Heading=FMath::FixedTurn(Heading,Target,D*380);if(Walking)Gait+=Dist*.093;
 People[0].P=Boss;People[0].Yaw=Heading;
 for(int i=0;i<8;i++)Pose(i,Walking?1.f:0.f);
 if(FParse::Param(FCommandLine::Get(),TEXT("StudioCheck"))&&FParse::Param(FCommandLine::Get(),TEXT("ArtCloseUp"))){
  const FVector TargetPoint=People[1].P+FVector(0,0,99);
  const FVector ViewPoint=TargetPoint+FVector(231,116,30);
  Camera->SetActorLocationAndRotation(ViewPoint,(TargetPoint-ViewPoint).Rotation());
 }
 if(!Shot&&Clock>5&&FParse::Param(FCommandLine::Get(),TEXT("StudioCheck"))){Shot=true;FScreenshotRequest::RequestScreenshot(true);}
 if(Clock>8&&Shot)PlayerOwner->ConsoleCommand(TEXT("quit"));
}
void AStudioHUD::Pose(int32 i,float dt){
 auto& A=People[i];auto M=A.Body;if(!M||!A.Rest.Num())return;
 const bool busy=Doing[i].Num()>0&&Clock-LastOK<5;
 float t=Clock+1.38f*i,nod=FMath::Sin(t*2.1f);
 double nap=busy?0:FMath::Pow(FMath::Max(0.,FMath::Sin(t*.42)),9.);
 auto Dir=A.Front,S=A.Side,Z=FVector::UpVector;
 FVector Bob(0,0,i?0:dt*2.6*FMath::Abs(FMath::Sin(Gait)));
 M->SetWorldTransform(FTransform(FRotator(0,A.Yaw-A.Face,0),A.P+FVector(0,0,A.Offset)+Bob,FVector(A.Scale)));
 auto& Ref=M->GetSkinnedAsset()->GetRefSkeleton();auto& Bones=M->BoneSpaceTransforms;
 if(Bones.Num()!=A.Rest.Num())return;
 TArray<FTransform> C;C.SetNumUninitialized(Bones.Num());
 for(int k=0;k<Bones.Num();k++){
 int parent=Ref.GetParentIndex(k);FTransform T=A.Rest[k];if(parent>=0)T=T*C[parent];
 FName N=Ref.GetBoneName(k);
 auto Turn=[&](FVector Axis,double Degrees){T.SetRotation((FQuat(Axis,FMath::DegreesToRadians(Degrees))*T.GetRotation()).GetNormalized());};
 auto Aim=[&](FName Child,FVector GoalDir){int B=Ref.FindBoneIndex(Child);if(B<0)return;
 auto V=T.TransformVector(A.Rest[B].GetTranslation()).GetSafeNormal();
 T.SetRotation((FQuat::FindBetweenNormals(V,GoalDir.GetSafeNormal())*T.GetRotation()).GetNormalized());};
 if(N==TEXT("spine_01"))Turn(S,i?(busy?13:5)+nod*1.4+nap*12:dt*5+1.5*nod);
 double look=i?FMath::Clamp((172.-FVector::Dist2D(Boss,A.P))/55.,0.,1.):0;
 if(N==TEXT("spine_02")&&i)Turn(Z,look*(A.P.Y>0?22:-22));
 if(N==TEXT("head")){
 Turn(S,i?4+nod*3+nap*24-7*look:-11+3*nod);
 Turn(Z,i?(busy?6:17)*sin(t*.93)+(Inspect==i?16:0)+look*(A.P.Y>0?40:-40):9*sin(t));}
 for(int s:{-1,1}){
 double wave=dt*FMath::Sin(Gait)*s;
 double tap=sin(t*(busy?17:5)+s*1.65);
 if(N==(s<0?TEXT("thigh_l"):TEXT("thigh_r")))Aim(s<0?TEXT("calf_l"):TEXT("calf_r"),i?Dir-Z*.12+S*s*.12:-Z+Dir*wave*.62+S*s*.08);
 if(N==(s<0?TEXT("calf_l"):TEXT("calf_r")))Aim(s<0?TEXT("foot_l"):TEXT("foot_r"),-Z+Dir*(i?-.17:.36*wave-.42*dt*FMath::Max(0.,-s*cos(Gait))));
 if(N==(s<0?TEXT("upperarm_l"):TEXT("upperarm_r")))Aim(s<0?TEXT("lowerarm_l"):TEXT("lowerarm_r"),i?Dir*.74-Z+S*s*.21:-Z+S*s*.23-Dir*.46*wave);
 if(N==(s<0?TEXT("lowerarm_l"):TEXT("lowerarm_r")))Aim(s<0?TEXT("hand_l"):TEXT("hand_r"),i?Dir-S*s*.28+Z*(.13+tap*(busy?.20:.08)):((s==1&&dt==0)?Dir+Z*(.55+.48*nod)-S*.3:-Z+Dir*(.32-wave*.5)));
 }
 C[k]=T;Bones[k]=parent<0?T:T.GetRelativeTransform(C[parent]);
 }
 M->MarkRefreshTransformDirty();
}
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/StaticMesh.h"
void AStudioHUD::Scene(){
 auto Mat=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
 const FString Cube="Cube",Ball="Sphere",Cyl="Cylinder",Cone="Cone";
 auto Shape=[&](FString Kind,FVector P,FVector Size,FString C,FRotator R=FRotator::ZeroRotator){
 auto& K=Parts.FindOrAdd(Kind+C);
 if(!K){
 K=NewObject<UInstancedStaticMeshComponent>(Room);
 K->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,*(TEXT("/Engine/BasicShapes/")+Kind+TEXT(".")+Kind)));
 K->SetCollisionEnabled(ECollisionEnabled::NoCollision);
 K->RegisterComponent();auto D=UMaterialInstanceDynamic::Create(Mat,K);
 if(D){D->SetVectorParameterValue(TEXT("Color"),FLinearColor::FromSRGBColor(FColor::FromHex(C)));K->SetMaterial(0,D);}
 }
 K->AddInstance(FTransform(R,P,Size*.01));
 };
 auto Lamp=[&](FVector P,float Power,FColor C,float Radius){
 auto L=NewObject<UPointLightComponent>(Room);L->RegisterComponent();L->SetWorldLocation(P);
 L->SetIntensity(Power);L->SetAttenuationRadius(Radius);L->SetLightColor(C);L->SetCastShadows(false);L->SetSourceRadius(32);
 };
 const FString Ink="23263B",Wood="E9A262",Dark="754234",Paper="FFE3C0",Blue="36538C",Orange="FF8539",Mint="59C6C2";
 auto Sun=NewObject<UDirectionalLightComponent>(Room);
 Sun->RegisterComponent();Sun->SetWorldRotation(FRotator(-53,34,0));Sun->SetIntensity(3.2f);Sun->SetLightColor(FColor(255,232,213));Sun->SetDynamicShadowDistanceMovableLight(2100);
 Lamp({-75,-200,325},5800,FColor(255,226,196),1100);Lamp({50,350,280},5200,FColor(205,220,255),990);
 Lamp({300,0,275},4600,FColor(255,201,138),800);Lamp({-320,60,200},3000,FColor(255,219,182),720);
 Shape(Cube,{0,0,-9},{1550,1600,16},Dark);
 for(int k=-19;k<=13;k++)for(int j=-2;j<=2;j++)
 Shape(Cube,{k*35.,j*323.+((k%2)*95),-2.2},{34.7,322,4},(k+j)%3?"DFB792":"D3A880");
 Shape(Cube,{459,0,220},{15,1430,615},Paper);
 for(int s:{-1,1}){
 Shape(Cube,{30,s*582.,155},{870,18,340},s<0?"DFA176":"B17D67");
 for(int k=0;k<6;k++)Shape(Cube,{20.+k*68,s*570.,166},{61,5,163},k%2?"F8DCA9":Blue);
 }
 Shape(Cyl,{-118,0,0},{304,304,2},Blue);Shape(Cyl,{-118,0,1},{288,288,1},Paper);
 Shape(Cyl,{-118,0,2},{254,254,1},"9D8B92");
 for(int s:{-1,1})Shape(Cyl,{-118,s*41.,2.5},{54,26,1},Paper);
 Shape(Cube,{445,0,206},{7,350,170},Dark);Shape(Cube,{440,0,206},{5,342,162},"F5D5AB");
 Shape(Cube,{433,0,220},{10,97,58},Ink);Shape(Cube,{426,0,220},{6,78,43},"FEEBCB");
 Shape(Cyl,{433,0,258},{7,7,28},Ink);Shape(Ball,{433,0,275},{16,16,16},Ink);
 for(int s:{-1,1})Shape(Ball,{422,s*19.,220},{9,12,21},Ink);
 for(int s:{-1,1}){
 Shape(Cube,{440,s*293.,200},{20,175,247},Blue);
 for(int k=0;k<12;k++)Shape(Cube,{426,s*293.,94.+k*19},{8,166,8},"B8DDE5");
 }
 for(int b=0;b<2;b++){
 Shape(Cube,{383,380.+90*b,128},{100,84,256},Ink);
 for(int k=0;k<17;k++){
 Shape(Cube,{331,380.+90*b,13.+k*14},{4,79,11},"40394B");
 for(int a=0;a<6;a++)Shape(Cube,{328,350.+90*b+a*11,14.+k*14},{3,6,3},(a+k)%4?Mint:Orange);
 }}
 auto Plant=[&](FVector P,double S){
 Shape(Cyl,P+FVector(0,0,10*S),FVector(22,22,23)*S,Paper);
 for(int k=0;k<7;k++){float a=k*2.4f;
 Shape(Ball,P+FVector(9*cos(a),9*sin(a),34+k%3*4)*S,FVector(9,10,36)*S,k%2?"317252":"76983C",FRotator(-26-k%3*9,k*137,0));}
 };
 Plant({350,-482,0},3.5); Plant({390,223,0},2.8);
 Shape(Cube,{404,0,80},{72,420,10},Wood);Plant({397,-145,85},1.18);Plant({395,126,85},.94);
 for(int k=0;k<6;k++){
 Shape(Cube,{392,65.,88.+5*k},{32,47,5},k%2?Blue:Orange,FRotator(0,k*3,0));
 Shape(Cube,{434.,-140.+(k%3)*30,202.+(k/3)*35},{3,25,26},k%3?Orange:Mint,FRotator(k*4,0,0));
 Shape(Ball,{431.,-140.+(k%3)*30,212.+(k/3)*35},{5,5,5},Blue);
 }
 for(int s:{-1,1}){
 for(int k=0;k<5;k++){
 double h=100+46*k;
 Shape(Cube,{18,s*539.,h},{167,60,5},Wood);
 for(int b=0;b<9;b++){
 double bh=22+(b*5+k*11)%16;
 Shape(Cube,{-50.+b*15,s*532.,h+bh*.5+2},{13,34,bh},(b+k)%3?((b+k)%2?Ink:Dark):Orange);
 Shape(Cube,{-50.+b*15,s*514.,h+9},{9,2,3},Paper);
 }}
 for(int k:{-1,1})Shape(Cube,{18.+k*83,s*538.,190},{6,62,201},Ink);
 Shape(Cube,{303.,s*570.,227},{225,12,158},Dark);
 for(int a=0;a<4;a++)for(int b=0;b<2;b++){
 Shape(Cube,{223.+a*52,s*562.,191.+b*68},{45,2,61},Paper);
 Shape(Ball,{223.+a*52,s*559.,193.+b*68},{24,3,23},(a+b)%2?Orange:Blue);
 Shape(Ball,{223.+a*52,s*559.,174.+b*68},{18,3,18},Ink);}
 Shape(Cube,{-419,s*409.,56},{128,266,112},Dark);Shape(Cube,{-419,s*409.,116},{133,270,9},Wood);
 Plant({-393,s*322.,120},1.16);
 for(int l=0;l<5;l++)Shape(Cube,{-383,s*466.,125.+l*10},{56,69,10},l%2?Ink:Orange,FRotator(0,l*4,0));
 Shape(Ball,{-382,s*388.,143},{42,46,48},Paper);
 Shape(Ball,{-382,s*388.,184},{54,65,52},Paper);
 Shape(Ball,{-407,s*388.,184},{15,54,37},Ink);
 for(int b:{-1,1})Shape(Ball,{-414,s*388.+b*12,184},{6,7,14},Mint);
 }
 for(int i=1;i<8;i++){
 auto& P=People[i];FRotator Y(0,P.Yaw,0);
 auto At=[&](double X,double A,double Z){return P.P+Y.RotateVector({X,A,Z});};
 auto Part=[&](double X,double A,double Z,double L,double W,double H,FString C,FString K=TEXT("Cube"),float r=0){
 Shape(K,At(X,A,Z),{L,W,H},C,FRotator(0,P.Yaw+r,0));};
 Part(65,0,69,84,195,6,Wood);Part(67,0,64,76,190,5,Dark);
 for(int s:{-1,1})for(int d:{-1,1})Part(65+s*32,d*87,32,7,7,64,Ink);
 Part(68,-64,31,63,47,62,"59484B");
 for(int k=0;k<3;k++){Part(35,-64,11+k*20,3,44,18,"BA9782");Part(32,-64,16+k*20,4,13,2,Ink);}
 Part(0,0,43,55,59,11,Blue,Cyl);Part(0,0,24,10,10,38,Ink,Cyl);
 Part(-27,0,67,9,56,54,Blue);Part(-32,0,66,4,46,41,Ink);
 Part(-27,0,89,10,56,17,Blue,Ball);
 for(int s:{-1,1}){Part(4,s*28,54,5,4,23,Ink);Part(4,s*28,65,31,6,5,Ink);}
 if(i==1||i==6||i==7){
 Part(88,-85,77,21,21,8,Ink,Cyl);Part(88,-85,112,4,4,69,Dark,Cyl);
 Part(75,-85,146,28,4,5,Dark);Part(62,-85,140,29,29,24,Orange,Cone);
 Part(62,-85,129,15,15,15,Paper,Ball);Lamp(At(61,-85,125),320,FColor(255,180,88),160);
 }
 for(int k=0;k<5;k++){double a=1.25664*k;Part(13*cos(a),13*sin(a),9,29,6,4,Ink,Cube,k*72);Part(26*cos(a),26*sin(a),5,11,9,10,Ink,Ball);}
 for(int s:{-1,1}){
 double c=s*39;Part(84,c,77,19,33,6,Ink);Part(87,c,96,7,6,41,Ink);
 Part(82,c,119,6,77,55,Ink);Part(78.3,c,119,2,73,50,"39425B");
 Part(77,c,141,1,71,3,Blue);
 for(int k=0;k<8;k++)Part(76.6,c+25,101+k*5,.8,11+k%3*3,2,k%4?"8695AC":Orange);
 for(int k=0;k<6;k++)Part(76.6,c-30,107+k*6,.8,6,3,k%2?Mint:Paper);
 if(i==6||i==7){for(int k=0;k<7;k++)Part(76,c-21+k*6,110+k%3*3,1,4,10+k%3*6,k%2?Mint:Orange);}
 else {Part(76,c-3,124,1.5,22,21,s<0?Paper:"A4BDDD",Ball);Part(76,c-3,107,1.5,14,16,s<0?Paper:"A4BDDD",Ball);
 for(int d:{-1,1}){Part(76,c-3+d*7,134,2,8,10,Paper,Cone);Part(74,c-3+d*5,125,2,3,6,Ink,Ball);}}
 }
 Part(39,0,74,18,49,3,Ink);for(int k=0;k<4;k++)for(int l=0;l<12;l++)Part(32+k*4,-22+l*4,76,3,3,1,k==0&&l==0?Orange:"7D8294");
 Part(42,35,75,12,9,6,Ink,Ball);Part(42,-46,81,14,14,18,Paper,Cyl);Part(42,-46,90.2,12,12,1,Dark,Cyl);
 for(int k=0;k<3;k++)Part(56,71,75+k*5,27,36,5,k%2?Blue:Orange,Cube,k*8);
 Plant(At(45,-78,72),.83);Lamp(At(61,0,133),120,FColor(170,216,255),157);
 }
}



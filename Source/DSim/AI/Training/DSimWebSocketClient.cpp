#include "DSim/AI/Training/DSimWebSocketClient.h"
#include "WebSocketsModule.h"
#include "IWebSocket.h"
#include "Async/Async.h"

UDSimWebSocketClient::UDSimWebSocketClient()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UDSimWebSocketClient::Connect(const FString& Url)
{
	check(IsInGameThread());
	if (Socket.IsValid() && CurrentUrl == Url && Socket->IsConnected()) return;
	if (Socket.IsValid())
	{
		bClosing = true;
		Socket->OnConnected().RemoveAll(this);
		Socket->OnMessage().RemoveAll(this);
		Socket->OnConnectionError().RemoveAll(this);
		Socket->OnClosed().RemoveAll(this);
		Socket->Close();
		Socket.Reset();
	}
	bClosing = false;
	const uint32 Generation = ++ConnectionGeneration;
	CurrentUrl = Url;
	Socket = FWebSocketsModule::Get().CreateWebSocket(Url);
	TWeakObjectPtr<UDSimWebSocketClient> WeakThis(this);
	Socket->OnConnected().AddLambda([WeakThis, Generation]()
	{
		AsyncTask(ENamedThreads::GameThread, [WeakThis, Generation]() { if (WeakThis.IsValid() && WeakThis->ConnectionGeneration == Generation) WeakThis->DispatchConnected(); });
	});
	Socket->OnMessage().AddLambda([WeakThis, Generation](const FString& Text)
	{
		AsyncTask(ENamedThreads::GameThread, [WeakThis, Generation, Text]() { if (WeakThis.IsValid() && WeakThis->ConnectionGeneration == Generation) WeakThis->DispatchText(Text); });
	});
	Socket->OnConnectionError().AddLambda([WeakThis, Generation](const FString& Reason)
	{
		AsyncTask(ENamedThreads::GameThread, [WeakThis, Generation, Reason]() { if (WeakThis.IsValid() && WeakThis->ConnectionGeneration == Generation) WeakThis->DispatchFailure(Reason); });
	});
	Socket->OnClosed().AddLambda([WeakThis, Generation](int32 Code, const FString& Reason, bool)
	{
		AsyncTask(ENamedThreads::GameThread, [WeakThis, Generation, Code, Reason]()
		{
			if (WeakThis.IsValid() && WeakThis->ConnectionGeneration == Generation && !WeakThis->bClosing)
				WeakThis->DispatchFailure(FString::Printf(TEXT("socket closed %d: %s"), Code, *Reason));
		});
	});
	Socket->Connect();
}

bool UDSimWebSocketClient::SendText(const FString& Text)
{
	check(IsInGameThread());
	if (!IsConnected()) return false;
	Socket->Send(Text);
	return true;
}

bool UDSimWebSocketClient::IsConnected() const { return Socket.IsValid() && Socket->IsConnected(); }
void UDSimWebSocketClient::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	OnTick.Broadcast();
}
void UDSimWebSocketClient::DispatchConnected() { check(IsInGameThread()); OnConnected.Broadcast(); }
void UDSimWebSocketClient::DispatchText(const FString& Text) { check(IsInGameThread()); OnText.Broadcast(Text); }
void UDSimWebSocketClient::DispatchFailure(const FString& Reason) { check(IsInGameThread()); OnFailure.Broadcast(Reason); }

void UDSimWebSocketClient::EndPlay(const EEndPlayReason::Type Reason)
{
	bClosing = true;
	++ConnectionGeneration;
	if (Socket.IsValid())
	{
		Socket->Close();
		Socket.Reset();
	}
	Super::EndPlay(Reason);
}

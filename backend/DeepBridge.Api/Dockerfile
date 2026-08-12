FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS base
WORKDIR /app
EXPOSE 8080

FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY ["DeepBridge.Api/DeepBridge.Api.csproj", "DeepBridge.Api/"]
COPY ["DeepBridge.Application/DeepBridge.Application.csproj", "DeepBridge.Application/"]
COPY ["DeepBridge.Domain/DeepBridge.Domain.csproj", "DeepBridge.Domain/"]
COPY ["DeepBridge.Infrastructure/DeepBridge.Infrastructure.csproj", "DeepBridge.Infrastructure/"]
RUN dotnet restore "DeepBridge.Api/DeepBridge.Api.csproj"
COPY . .
WORKDIR "/src/DeepBridge.Api"
RUN dotnet build "DeepBridge.Api.csproj" -c Release -o /app/build

FROM build AS publish
RUN dotnet publish "DeepBridge.Api.csproj" -c Release -o /app/publish /p:UseAppHost=false

FROM base AS final
WORKDIR /app
COPY --from=publish /app/publish .
ENTRYPOINT ["dotnet", "DeepBridge.Api.dll"]

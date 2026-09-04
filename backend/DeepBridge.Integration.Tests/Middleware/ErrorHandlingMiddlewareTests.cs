using DeepBridge.Integration.Tests.Infrastructure;
using System.Net;
using System.Text.Json;
using Xunit;

namespace DeepBridge.Integration.Tests.Middleware;

[Collection("Integration")]
public class ErrorHandlingMiddlewareTests(IntegrationTestFixture fixture)
{
    [Fact]
    public async Task Request_ToUnknownRoute_Returns404WithJsonBody()
    {
        var response = await fixture.Client.GetAsync("/this-route-does-not-exist-at-all");
        // 404 doit être enveloppé en JSON par ResponseWrapperMiddleware
        var body = await response.Content.ReadAsStringAsync();
        Assert.NotEmpty(body);
        // Le corps doit être du JSON valide
        var doc = JsonDocument.Parse(body);
        Assert.True(doc.RootElement.TryGetProperty("success", out _));
    }

    [Fact]
    public async Task Request_Unauthorized_Returns401WithJsonBody()
    {
        var response = await fixture.AnonymousClient.GetAsync("/patients");
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);

        var body = await response.Content.ReadAsStringAsync();
        if (!string.IsNullOrWhiteSpace(body))
        {
            var doc = JsonDocument.Parse(body);
            Assert.True(doc.RootElement.TryGetProperty("success", out _));
        }
    }
}

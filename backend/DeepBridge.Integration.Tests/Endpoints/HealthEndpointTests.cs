using DeepBridge.Integration.Tests.Infrastructure;
using System.Net;
using System.Text.Json;
using Xunit;

namespace DeepBridge.Integration.Tests.Endpoints;

[Collection("Integration")]
public class HealthEndpointTests(IntegrationTestFixture fixture)
{
    [Fact]
    public async Task GetHealth_ReturnsOk()
    {
        var response = await fixture.Client.GetAsync("/health");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);

        var body = await response.Content.ReadAsStringAsync();
        var doc = JsonDocument.Parse(body);
        Assert.True(doc.RootElement.TryGetProperty("data", out _));
    }
}

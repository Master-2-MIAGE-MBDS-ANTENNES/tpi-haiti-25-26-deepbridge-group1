using DeepBridge.Integration.Tests.Infrastructure;
using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Xunit;

namespace DeepBridge.Integration.Tests.Endpoints;

[Collection("Integration")]
public class PatientEndpointTests(IntegrationTestFixture fixture)
{
    [Fact]
    public async Task GetPatients_Unauthenticated_Returns401()
    {
        var response = await fixture.AnonymousClient.GetAsync("/patients");
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task GetPatients_Authenticated_ReturnsOk()
    {
        var response = await fixture.Client.GetAsync("/patients");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);

        var body = await response.Content.ReadAsStringAsync();
        var doc = JsonDocument.Parse(body);
        Assert.True(doc.RootElement.GetProperty("success").GetBoolean());
    }

    [Fact]
    public async Task CreateAndGetPatient_RoundTrip()
    {
        var req = new
        {
            first_name = "Jean",
            last_name  = "Dupont",
            medical_record_number = $"MRN-{Guid.NewGuid():N}"[..20],
            sex = "M"
        };

        var createResponse = await fixture.Client.PostAsJsonAsync("/patients", req);
        Assert.Equal(HttpStatusCode.Created, createResponse.StatusCode);

        var createBody = await createResponse.Content.ReadAsStringAsync();
        var doc = JsonDocument.Parse(createBody);
        var id  = doc.RootElement.GetProperty("data").GetProperty("id").GetString();
        Assert.NotNull(id);

        var getResponse = await fixture.Client.GetAsync($"/patients/{id}");
        Assert.Equal(HttpStatusCode.OK, getResponse.StatusCode);
    }

    [Fact]
    public async Task GetPatient_NotFound_Returns404WithJsonBody()
    {
        var response = await fixture.Client.GetAsync($"/patients/{Guid.NewGuid()}");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);

        var body = await response.Content.ReadAsStringAsync();
        var doc  = JsonDocument.Parse(body);
        // ResponseWrapperMiddleware ou handler direct doit renvoyer un JSON
        Assert.True(doc.RootElement.TryGetProperty("success", out var success));
        Assert.False(success.GetBoolean());
    }
}

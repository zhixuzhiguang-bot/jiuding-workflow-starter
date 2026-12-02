param([switch]$TestEmptyCache)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $uri = [Uri]$request.url
    if ($uri.Scheme -ne 'https' -or $uri.Host -ne 'graph.microsoft.com' -or $uri.Port -ne 443 -or $uri.UserInfo -or -not $uri.AbsolutePath.StartsWith('/v1.0/')) { throw 'INVALID_URL' }
    # Public Azure.Identity API, pinned official SDK dependencies and documented SDK cache convention.
    $module = Get-Module -ListAvailable Microsoft.Graph.Authentication | Where-Object Version -eq '2.42.0' | Select-Object -First 1
    if ($null -eq $module) { throw 'PINNED_GRAPH_MODULE_MISSING' }
    $deps = Join-Path $module.ModuleBase 'Dependencies'
    foreach ($name in @('Microsoft.IdentityModel.Abstractions.dll','Core/Microsoft.Identity.Client.dll','Core/Microsoft.Identity.Client.Extensions.Msal.dll','Core/Azure.Core.dll','System.Memory.Data.dll','System.ClientModel.dll','Azure.Identity.dll')) { Add-Type -Path (Join-Path $deps $name) }
    $options = [Azure.Identity.DeviceCodeCredentialOptions]::new()
    $options.ClientId = '14d82eec-204b-4c2f-b7e8-296a70dab67e'
    $options.TenantId = [string]$request.tenant_id
    $options.DisableAutomaticAuthentication = $true
    $authRecordPath = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.mg/mg.authrecord.json'
    $stream = [IO.File]::OpenRead($authRecordPath)
    try { $options.AuthenticationRecord = [Azure.Identity.AuthenticationRecord]::Deserialize($stream,[Threading.CancellationToken]::None) } finally { $stream.Dispose() }
    $cache = [Azure.Identity.TokenCachePersistenceOptions]::new()
    $cache.Name = if ($TestEmptyCache) { 'mail-monitor-test-empty-' + [Guid]::NewGuid().ToString('N') } else { 'mg.msal.cache' }
    $options.TokenCachePersistenceOptions = $cache
    $credential = [Azure.Identity.DeviceCodeCredential]::new($options)
    $tokenContext = [Azure.Core.TokenRequestContext]::new([string[]]@('https://graph.microsoft.com/Mail.Read'),$null)
    $access = $credential.GetToken($tokenContext,[Threading.CancellationToken]::None)
    $headers = @{ Authorization = 'Bearer ' + $access.Token; Prefer = 'IdType="ImmutableId", outlook.body-content-type="text", odata.maxpagesize=50' }
    $identityResponse = Invoke-WebRequest -Method GET -Uri 'https://graph.microsoft.com/v1.0/me?$select=id,mail,userPrincipalName' -Headers $headers -MaximumRedirection 0 -TimeoutSec 30
    $identity = $identityResponse.Content | ConvertFrom-Json
    if ($identity.mail -ine $request.account -or $identity.id -ne $request.expected_account_id) { throw 'WRONG_GRAPH_ACCOUNT_OR_AUTH_TYPE' }
    $result = Invoke-WebRequest -Method GET -Uri $uri.AbsoluteUri -Headers $headers -MaximumRedirection 0 -TimeoutSec 30
    [Console]::Out.WriteLine($result.Content)
} catch {
    # Metadata only; never dump request headers, auth context objects or tokens.
    $exception = $_.Exception
    $authRequired = $false
    while ($null -ne $exception) {
        if ($exception.GetType().FullName -eq 'Azure.Identity.AuthenticationRequiredException') { $authRequired = $true }
        $exception = $exception.InnerException
    }
    $message = if ($authRequired) { 'auth_required_silent_only' } else { 'GRAPH_SILENT_BRIDGE_FAILED:' + $_.FullyQualifiedErrorId }
    [Console]::Out.WriteLine((@{bridge_error=$message} | ConvertTo-Json -Compress))
    exit 2
}

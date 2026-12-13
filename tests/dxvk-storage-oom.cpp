#include <d3d11.h>
#include <d3dcompiler.h>
#include <initializer_list>
#include <cstdio>
#include <cstring>

static int errors;
template<typename T>
static void check(const char* name, HRESULT hr, T* object, HRESULT expected) {
  bool ok = hr == expected && (SUCCEEDED(hr) ? object != nullptr : object == nullptr);
  std::printf("%s hr=%08lx output=%s %s\n", name, (unsigned long)hr,
              object ? "set" : "null", ok ? "PASS" : "FAIL");
  errors += !ok;
  if (object && object != reinterpret_cast<T*>(1)) object->Release();
}

static bool copyTest(ID3D11Device* dev) {
  // Request an inline copy from an active render target to a texture
  // created without UAV usage. Verify the fallback by reading it back.
  ID3D11DeviceContext* ctx = nullptr;
  dev->GetImmediateContext(&ctx);
  const char* shader =
    "float4 vs(uint id : SV_VertexID) : SV_Position {"
    "  return float4(id == 2 ? 3.0 : -1.0, id == 1 ? 3.0 : -1.0, 0.0, 1.0); }"
    "float4 ps() : SV_Target { return float4(1, 0, 0, 1); }";
  ID3DBlob *v = nullptr, *p = nullptr;
  ID3D11VertexShader* vs = nullptr;
  ID3D11PixelShader* ps = nullptr;
  ID3D11Texture2D *src = nullptr, *dst = nullptr, *cpu = nullptr;
  ID3D11RenderTargetView* rtv = nullptr;
  D3D11_TEXTURE2D_DESC desc = {319, 64, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, {1, 0},
    D3D11_USAGE_DEFAULT, D3D11_BIND_RENDER_TARGET};
  D3D11_VIEWPORT viewport = {0, 0, 319, 64, 0, 1};
  D3D11_MAPPED_SUBRESOURCE data = {};
  bool ok = false;
  do {
    if (FAILED(D3DCompile(shader, std::strlen(shader), nullptr, nullptr, nullptr,
                          "vs", "vs_5_0", 0, 0, &v, nullptr))
     || FAILED(D3DCompile(shader, std::strlen(shader), nullptr, nullptr, nullptr,
                          "ps", "ps_5_0", 0, 0, &p, nullptr))
     || FAILED(dev->CreateVertexShader(v->GetBufferPointer(), v->GetBufferSize(), nullptr, &vs))
     || FAILED(dev->CreatePixelShader(p->GetBufferPointer(), p->GetBufferSize(), nullptr, &ps))
     || FAILED(dev->CreateTexture2D(&desc, nullptr, &src))
     || FAILED(dev->CreateRenderTargetView(src, nullptr, &rtv))) break;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    if (FAILED(dev->CreateTexture2D(&desc, nullptr, &dst))) break;
    desc.BindFlags = 0;
    desc.Usage = D3D11_USAGE_STAGING;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    if (FAILED(dev->CreateTexture2D(&desc, nullptr, &cpu))) break;

    ctx->OMSetRenderTargets(1, &rtv, nullptr);
    ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ctx->RSSetViewports(1, &viewport);
    ctx->VSSetShader(vs, nullptr, 0);
    ctx->PSSetShader(ps, nullptr, 0);
    ctx->Draw(3, 0);
    ctx->CopyResource(dst, src);
    ctx->CopyResource(cpu, dst);
    if (FAILED(ctx->Map(cpu, 0, D3D11_MAP_READ, 0, &data))) break;
    ok = true;
    for (UINT y = 0; y < desc.Height; y++) {
      auto row = reinterpret_cast<const UINT*>(static_cast<const char*>(data.pData) + y * data.RowPitch);
      for (UINT x = 0; x < desc.Width; x++)
        ok &= row[x] == 0xff0000ffu;
    }
    ctx->Unmap(cpu, 0);
  } while (false);
  ctx->ClearState();
  for (IUnknown* obj : { static_cast<IUnknown*>(rtv), static_cast<IUnknown*>(src),
                        static_cast<IUnknown*>(dst), static_cast<IUnknown*>(cpu),
                        static_cast<IUnknown*>(vs), static_cast<IUnknown*>(ps),
                        static_cast<IUnknown*>(v), static_cast<IUnknown*>(p) })
    if (obj) obj->Release();
  ctx->Release();
  return ok;
}

int main(int argc, char** argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  ID3D11Device* dev = nullptr;
  auto hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
      nullptr, 0, D3D11_SDK_VERSION, &dev, nullptr, nullptr);
  if (FAILED(hr)) {
    std::printf("Device creation failed %08lx\n", (unsigned long)hr);
    return 2;
  }
  HRESULT expected = argc == 2 && !std::strcmp(argv[1], "inject") ? E_OUTOFMEMORY : S_OK;
  D3D11_BUFFER_DESC b = {};
  b.BindFlags = D3D11_BIND_VERTEX_BUFFER;
  static unsigned char bytes[94720] = {};
  D3D11_SUBRESOURCE_DATA initial = { bytes };
  for (int iteration = 0; iteration != 2; iteration++) {
    auto buffer = reinterpret_cast<ID3D11Buffer*>(1);
    b.ByteWidth = 524544;
    hr = dev->CreateBuffer(&b, nullptr, &buffer);
    check("buffer", hr, buffer, expected);
    b.ByteWidth = sizeof(bytes);
    buffer = reinterpret_cast<ID3D11Buffer*>(1);
    hr = dev->CreateBuffer(&b, &initial, &buffer);
    check("staging", hr, buffer, expected);
    D3D11_TEXTURE1D_DESC a = {317, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM,
      D3D11_USAGE_DEFAULT, D3D11_BIND_SHADER_RESOURCE};
    auto t1 = reinterpret_cast<ID3D11Texture1D*>(1);
    hr = dev->CreateTexture1D(&a, nullptr, &t1);
    check("texture1d", hr, t1, expected);
    D3D11_TEXTURE2D_DESC c = {317, 64, 1, 1, a.Format, {1, 0}, a.Usage, a.BindFlags};
    auto t2 = reinterpret_cast<ID3D11Texture2D*>(1);
    hr = dev->CreateTexture2D(&c, nullptr, &t2);
    check("texture2d", hr, t2, expected);
    D3D11_TEXTURE3D_DESC d = {317, 32, 4, 1, a.Format, a.Usage, a.BindFlags};
    auto t3 = reinterpret_cast<ID3D11Texture3D*>(1);
    hr = dev->CreateTexture3D(&d, nullptr, &t3);
    check("texture3d", hr, t3, expected);
    b.ByteWidth = 0;
    buffer = reinterpret_cast<ID3D11Buffer*>(1);
    hr = dev->CreateBuffer(&b, nullptr, &buffer);
    check("invalid", hr, buffer, E_INVALIDARG);
    b.ByteWidth = 4096;
    buffer = nullptr;
    hr = dev->CreateBuffer(&b, &initial, &buffer);
    check("recovery-buffer", hr, buffer, S_OK);
    c.Width = 320;
    t2 = nullptr;
    hr = dev->CreateTexture2D(&c, nullptr, &t2);
    check("recovery-image", hr, t2, S_OK);
  }
  bool copied = copyTest(dev);
  std::printf("copy-readback %s\n", copied ? "PASS" : "FAIL");
  errors += !copied;
  dev->Release();
  return errors ? 1 : 0;
}

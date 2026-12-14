import { ExternalLink, FileText, KeyRound, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router'
import SectionHeading from '../components/SectionHeading'
import { licensingPictures, pictures } from '../lib/images.gen'

export default function About() {
  return (
    <div className="page-container about-page">
      <SectionHeading eyebrow="关于观易 · 初版 2026-12-02" title="一处读经与观变的书房" description="观易把用户整理的《周易》经传、注疏、字词、筮法与历史资料组织为一个本地优先的 Web 工具。它面向经典学习、方法复原与文本反思，而不是在线算命。" />
      <section className="about-stats"><div><strong>68</strong><span>篇经传</span></div><div><strong>216</strong><span>条注疏</span></div><div><strong>281</strong><span>条字词</span></div><div><strong>2</strong><span>种完整起卦流程</span></div></section>
      <div className="about-layout">
        <article>
          <section><p className="eyebrow">内容与方法</p><h2>程序做什么，不做什么</h2><p>六十四卦、四篇易传、注疏和字词均随站点入库，可检索、对照和离线阅读。铜钱法逐掷生成三枚钱币；揲蓍法完整执行四十九策、四营、三变定一爻、十八变成卦，并自动校验每一变。</p><p>程序根据六、七、八、九识别本卦、动爻与变卦，采用朱熹《易学启蒙·考变占》的七条规则选择主读文本。该规则是后世整理方案，并非唯一古法。程序不判断现实吉凶，也不把变卦解释为必然未来。</p></section>
          <section><p className="eyebrow">隐私与本地数据</p><h2>你的问题默认留在这里</h2><div className="about-feature"><ShieldCheck /><div><strong>不起账户，不上传起卦记录</strong><p>本站无账号体系、广告或行为分析脚本。问题、六爻与占卜结果只存在于当前页面；除非你主动复制、下载或发起 AI 请求，不会被发送到外部。</p></div></div><div className="about-feature"><KeyRound /><div><strong>BYOK 密钥只存于页面内存</strong><p>API Key 不写入 localStorage，刷新或关闭页面即清除。接口根地址和模型名会保存在此浏览器中。生成时由浏览器直接请求你指定的服务商；该服务商会看到请求正文与密钥，请阅读其隐私政策。</p></div></div><div className="about-feature"><FileText /><div><strong>可离线使用，也有明确边界</strong><p>首次加载后，已缓存的文献与工具可离线打开。AI 解读必须联网，并依赖服务商允许浏览器跨域访问；若不支持 CORS，本站不会暗中中转。清除浏览器站点数据会删除接口地址、模型名与离线缓存。</p></div></div></section>
          <section><p className="eyebrow">使用声明</p><h2>传统研读，不是预测承诺</h2><p>传统占筮没有可靠的科学预测效力。本站内容仅供古典文献学习、文化史研究与自我反思，不构成医疗、法律、投资或其他专业建议。重大现实决定应依据可核事实、专业意见和风险评估。</p></section>
        </article>
        <aside className="about-sidebar">
          <section><p className="eyebrow">版权与许可</p><h2>四类内容，四条许可，互不覆盖</h2><p>代码依 <strong>MIT</strong>；项目自撰与整理的文本（历史小传、注疏白话、字词辨析）依 <strong>CC BY-SA 4.0</strong>；古籍原文属 <strong>公有领域</strong>；配图逐张标注（公有领域 / CC0 / CC BY-SA 4.0）。引用中文维基文库等第三方来源的段落，仍依原出处所示许可使用；汉典等页面的权利不因本站引用摘要而转移。</p><p>四类许可互不覆盖：转载文本不因此获得配图的授权，转载配图也不改变文本的许可。代码与自撰文本的许可全文见仓库根目录的 <code>LICENSE</code> 与 <code>LICENSE-CC-BY-SA-4.0.txt</code>；配图的逐张来源、变更声明与署名要求见仓库根 <code>README.md</code> 的「许可」一节与 <code>assets/pics/README.md</code>。转载具体段落时，请随《征引文献台账》回到原页核对。</p><Link to="/history" className="text-link">查看征引文献台账</Link></section>
          <section><p className="eyebrow">图像来源</p><h2>逐张署名，不改写第三方许可</h2>
            <p>本站共 {pictures.length} 张配图，多来自 Wikimedia Commons，以公有领域与 CC0 为主；<strong>{licensingPictures.length} 张为 CC BY-SA 4.0，必须署名并以相同方式共享</strong>，逐条列在下表。转码只做尺寸与格式优化，不改变内容。</p>
            <ul className="credit-list">
              {licensingPictures.map((picture) => (
                <li key={picture.id}>
                  <span>{picture.alt}</span>
                  <span>{picture.license}{picture.author ? ` · ${picture.author}` : ' · 作者待补'} · {picture.credit}</span>
                  {picture.source ? <a href={picture.source} target="_blank" rel="noreferrer">Commons 原页<ExternalLink size={12} /></a> : null}
                </li>
              ))}
            </ul>
            <h3>其余配图</h3>
            <p>公有领域或 CC0，无强制署名义务；仍在本页与各图图注中保留来源。<Link to="/history" className="text-link">历史各章配图见源流页</Link></p>
          </section>
          <section><p className="eyebrow">内容复核</p><h3>资料入口</h3><p>历史小传末尾列有经传、注疏、史部与子部来源；征引台账区分“已核实”“仓库语料”“未在线核实”。凡标注待核或转述者，不应被当作逐字精确引文。</p><Link to="/notes" className="text-link">检索注疏编号</Link></section>
        </aside>
      </div>
    </div>
  )
}

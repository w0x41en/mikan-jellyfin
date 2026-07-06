from app.services.source import (
    parse_mikan_bangumi_providers,
    parse_mikan_home_catalog,
    parse_mikan_search_results,
)


def test_parse_mikan_home_catalog_cards() -> None:
    html = """
    <div class="sk-bangumi" data-dayofweek="0">
      <div id="data-row-0" class="row">&#x661F;&#x671F;&#x65E5;</div>
      <ul class="list-inline an-ul">
        <li>
          <span data-src="/images/Bangumi/201310/91d95f43.jpg?width=400&amp;height=400&amp;format=webp" class="js-expand_bangumi b-lazy" data-bangumiid="227"></span>
          <div class="num-node text-center">1</div>
          <div class="an-info">
            <div class="an-info-group">
              <div class="date-text">2026/06/06 更新</div>
              <a href="/Home/Bangumi/227" target="_blank" class="an-text" title="&#x540D;&#x4FA6;&#x63A2;&#x67EF;&#x5357;">&#x540D;&#x4FA6;&#x63A2;&#x67EF;&#x5357;</a>
            </div>
          </div>
        </li>
      </ul>
    </div>
    """

    entries = parse_mikan_home_catalog(html, "https://mikanani.me")

    assert len(entries) == 1
    entry = entries[0]
    assert entry.id == "227"
    assert entry.title == "名侦探柯南"
    assert entry.weekday == "星期日"
    assert entry.update_text == "2026/06/06 更新"
    assert entry.episode == 1
    assert (
        entry.cover_url
        == "https://mikanani.me/images/Bangumi/201310/91d95f43.jpg?width=400&height=400&format=webp"
    )
    assert entry.home_url == "https://mikanani.me/Home/Bangumi/227"
    assert entry.rss_url == "https://mikanani.me/RSS/Bangumi?bangumiId=227"


def test_parse_mikan_home_catalog_dedupes_repeated_cards() -> None:
    html = """
    <div class="sk-bangumi" data-dayofweek="1">
      <div id="data-row-1" class="row">星期一</div>
      <span data-src="/images/Bangumi/a.jpg" class="js-expand_bangumi" data-bangumiid="123"></span>
      <a href="/Home/Bangumi/123" class="an-text" title="测试番剧">测试番剧</a>
      <span data-src="/images/Bangumi/b.jpg" class="js-expand_bangumi" data-bangumiid="123"></span>
      <a href="/Home/Bangumi/123" class="an-text" title="测试番剧">测试番剧</a>
    </div>
    """

    assert len(parse_mikan_home_catalog(html, "https://mikanani.me")) == 1


def test_parse_mikan_search_results_cards() -> None:
    # Mikan /Home/Search lists matching bangumi as <a href="/Home/Bangumi/ID">
    # wrapping a span[data-src] cover and a div.an-text title — no
    # js-expand_bangumi span, no anchor an-text, and no weekday.
    html = """
    <ul class="list-inline an-ul" style="margin-top:20px;">
      <li>
        <a href="/Home/Bangumi/2833" target="_blank">
          <span data-src="/images/Bangumi/202210/429c1b7a.jpg?width=400&amp;height=400&amp;format=webp" class="b-lazy"></span>
          <div class="an-info">
            <div class="an-info-group">
              <div class="an-text" title="&#x5B64;&#x72EC;&#x6447;&#x6EDA;&#xFF01;">&#x5B64;&#x72EC;&#x6447;&#x6EDA;&#xFF01;</div>
            </div>
          </div>
        </a>
      </li>
    </ul>
    """

    entries = parse_mikan_search_results(html, "https://mikanani.me")

    assert len(entries) == 1
    entry = entries[0]
    assert entry.id == "2833"
    assert entry.title == "孤独摇滚！"
    assert entry.weekday is None
    assert (
        entry.cover_url
        == "https://mikanani.me/images/Bangumi/202210/429c1b7a.jpg?width=400&height=400&format=webp"
    )
    assert entry.home_url == "https://mikanani.me/Home/Bangumi/2833"
    assert entry.rss_url == "https://mikanani.me/RSS/Bangumi?bangumiId=2833"


def test_parse_mikan_search_results_ignores_release_table() -> None:
    # A release-only search result (bulk pack) carries no /Home/Bangumi link,
    # so it must yield no catalog entries.
    html = """
    <table><tbody>
      <tr class="js-search-results-row" data-itemindex="0">
        <td><a href="/Home/Episode/abc123" class="magnet-link-wrap">[整理搬运] 星际牛仔</a></td>
      </tr>
    </tbody></table>
    """

    assert parse_mikan_search_results(html, "https://mikanani.me") == []


def test_parse_mikan_bangumi_providers() -> None:
    html = """
    <div class="subgroup-list">
      <a class="subgroup-name subgroup-370" data-anchor="#370">LoliHouse</a>
      <a class="subgroup-name subgroup-202" data-anchor="#202">&#x751F;&#x8089;/&#x4E0D;&#x660E;&#x5B57;&#x5E55;</a>
    </div>
    <div class="subgroup-text" id="370">
      <a href="/Home/PublishGroup/223" target="_blank">LoliHouse</a>
      <a href="/RSS/Bangumi?bangumiId=3918&amp;subgroupid=370" class="mikan-rss" target="_blank">RSS</a>
      <a class="pull-right subgroup-subscribe" data-bangumiid="3918" data-subtitlegroupid="370">订阅</a>
    </div>
    <div class="episode-table">
      <a class="magnet-link-wrap" href="magnet:?xt=urn:btih:1">[LoliHouse] Test - 01</a>
      <a class="magnet-link-wrap" href="magnet:?xt=urn:btih:2">[LoliHouse] Test - 02</a>
    </div>
    <div class="subgroup-text" id="202">
      &#x751F;&#x8089;/&#x4E0D;&#x660E;&#x5B57;&#x5E55;
      <a href="/RSS/Bangumi?bangumiId=3918&amp;subgroupid=202" class="mikan-rss" target="_blank">RSS</a>
    </div>
    <div class="episode-table">
      <a class="magnet-link-wrap" href="magnet:?xt=urn:btih:3">Raw Test - 01</a>
    </div>
    """

    providers = parse_mikan_bangumi_providers(html, "https://mikanani.me", "3918")

    assert [provider.id for provider in providers] == ["370", "202"]
    assert providers[0].name == "LoliHouse"
    assert (
        providers[0].rss_url
        == "https://mikanani.me/RSS/Bangumi?bangumiId=3918&subgroupid=370"
    )
    assert providers[0].home_url == "https://mikanani.me/Home/PublishGroup/223"
    assert providers[0].release_count == 2
    assert providers[1].name == "生肉/不明字幕"
    assert (
        providers[1].rss_url
        == "https://mikanani.me/RSS/Bangumi?bangumiId=3918&subgroupid=202"
    )
    assert providers[1].release_count == 1

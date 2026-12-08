# Wiki archive triage

## Link repairs applied

The EotW conversion now sends the recurring ADW and BDW date links to [Edolas history](archive/eotiv/pages/30.wiki), which explains both eras. The Daimao War title variants lead to the war section on the same page. The converter also repairs the Air Treck, DeathWalker, Galactic Threats, and Hollow Beam Laser targets using the matching article or category.

The older Mana and Personal AI fragments resolve in [Unatro Val](archive/eotiv/pages/107.wiki) and [Artificial Intelligence](archive/eotiv/pages/170.wiki). The Great Human War link from [Seria Uiha](archive/eotiv/pages/759.wiki) leads to the section in [The Great Unanian War](archive/eotiv/pages/856.wiki). All repairs happen during conversion. The MediaWiki export remains the source snapshot.

## Latest revisions and renamed pages

The preview uses the latest exported revisions. It omits 54 redirect pages and the blank [Kaveni Navy](archive/eotiv/pages/608.wiki) title, which now resolves to [Kaveni Empire Navy](archive/eotiv/pages/578.wiki). Known old titles and redirect chains resolve from links inside the archive when the destination is included. [Tawe star system](archive/eotiv/pages/640.wiki), [KES Fury of Yama](archive/eotiv/pages/694.wiki), and [KES Jera](archive/eotiv/pages/698.wiki) have blank latest revisions.

## Discussions in the public build

The review covered 59 current discussion files across Talk, File talk, and User talk. The public build and search include all 47 files with discussion text, all from EotW. Seven redirect files and five empty or placeholder files stay outside the site. Article and file pages link to their discussions where available.

| Discussion | What it adds |
| --- | --- |
| [Hihnorac](archive/eotiv/pages/476.wiki) | Explains the retcon behind Hihnorac, Chiat, and Sal’Dero becoming core colonies. Construction preceded the arrival of the bulk of their populations. The current Hihnorac article has the colony data without that explanation. |
| [Galactic Calendar](archive/eotiv/pages/710.wiki) | Records why the game-start year was adjusted and why that did not move in-game events. This helps explain discrepancies with older timelines. |
| [Dae](archive/eotiv/pages/725.wiki) | Explains population losses and Saxcaene migration. The current article gives the population figure, and the discussion gives the rationale and records that an adjustment was made. |
| [The Realm of Light](archive/eotiv/pages/345.wiki), [Demons](archive/eotiv/pages/778.wiki), and [Warp Demons](archive/eotiv/pages/861.wiki) | Record author disagreements about how realms, domains, and the Warp fit together. Useful as editorial history, with competing accounts still present. |
| [303rd Shtazecai](archive/eotiv/pages/814.wiki) and [303rd.jpg](archive/eotiv/pages/798.wiki) | Document an old image-rendering problem. The image is present in the local export and linked by the current article. |
| [Main Page](archive/eotiv/pages/431.wiki) | Records Game-IV outages and recovery in 2012–13. One direct contact detail is redacted in the generated discussion. |

## Unsupported destinations

| Wiki | Unresolved page references | Distinct target strings | Examples |
| --- | ---: | ---: | --- |
| EotW | 517 | 398 | Shazcoi (8), Nobodies (5), Geis Walker Project (4). The Edolas article alone has 28 unresolved references. |
| FotV | 41 | 40 | Dior (2), Arcadonian Credit, and Republican Senate. The Iko Republic article accounts for 15. |
| Home | 2 | 2 | Both are missing help topics about starting or deleting a page. |

These references have no matching destination in the current preview sources. The report separately records the one missing section, `Galactic Network#Private Network`, from [Academian Islands](archive/eotiv/pages/772.wiki). The linked article exists. It discusses private communication but has no section for the agency network named in the link. Two Game-IV forum links and two links to the separate template wiki also appear in the report as external destinations.

## Missing images

| Wiki | Unavailable embed references | Distinct target strings | Examples |
| --- | ---: | ---: | --- |
| EotW | 207 | 187 | `KaidenYounge.png` (7), `RoryMame.png` (5), `TerryMarian.png` (2). Four references use `.jpg` as the entire filename. |
| FotV | 5 | 5 | The Arcadonian and Odekkan flag references, `Ki'Jan.jpg`, `Kurgesha.jpg`, and the Help example image. |
| Home | 1 | 1 | The Help example image, `ExampleImage.png`. |

The three main landing pages have no unresolved image embeds. All 292 uploads listed in the manifests are present. The report separately identifies one file description without a matching upload, [Avatar.png](archive/eotiv/pages/877.wiki), and 35 external image URLs that were not fetched. The original local upload directories yielded no matching filenames for the missing images, including under common thumbnail and historical filename prefixes.

Regenerate `.wiki-preview/report.json` for the complete source-page and target inventory. Counts above refer to source-page and target pairs.

# frozen_string_literal: true

require "jekyll-archives-v2"

module Jekyll
  # Keep year, tag and category links in the reader's current language.
  class ChinesePostArchive < ArchivesV2::Archive
    def template
      "/zh#{super}"
    end
  end

  class LocalizedPostArchives < Generator
    priority :lowest

    def generate(site)
      Array(site.config["archives"]).each do |archive|
        next unless archive.collection_name == "posts"

        documents = archive.documents
        chinese = documents.select { |doc| doc.data["lang"] == "zh" }
        archive.documents = documents.reject { |doc| doc.data["lang"] == "zh" }
        archive.data["lang"] = "en"
        next if chinese.empty?

        title = archive.type == "year" ? { year: archive.date.year.to_s } : archive.title
        translated = ChinesePostArchive.new(site, title, archive.type, "posts", chinese)
        translated.data["lang"] = "zh"
        translated.data["lang_alt"] = archive.url
        archive.data["lang_alt"] = translated.url
        site.pages << translated
      end
    end
  end
end

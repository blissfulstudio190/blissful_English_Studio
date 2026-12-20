Pod::Spec.new do |s|
  s.name = 'FavbreadShare'
  s.version = '1.0.0'
  s.summary = 'Share rendered Favbread images from the journal feed.'
  s.description = s.summary
  s.author = 'Blissful Studio'
  s.homepage = 'https://blissful-english.onrender.com'
  s.license = { :type => 'Proprietary' }
  s.platforms = { :ios => '15.1' }
  s.source = { :git => 'https://github.com/blissfulstudio190/blissful_English_Studio.git' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.source_files = '**/*.swift'
  s.swift_version = '5.9'
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES' }
end

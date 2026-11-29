// swift-tools-version: 6.3

import PackageDescription

let strictConcurrencySettings: [SwiftSetting] = [
    .enableExperimentalFeature("StrictConcurrency=complete"),
]

let package = Package(name: "unifi2mqtt",
                      platforms: [
                          .macOS(.v15),
                      ],
                      dependencies: [
                          .package(url: "https://github.com/apple/swift-argument-parser", from: "1.8.2"),
                          .package(url: "https://github.com/swift-server-community/mqtt-nio.git", exact: "3.0.0-rc.1"),
                          .package(url: "https://github.com/swift-server/async-http-client.git", from: "1.37.1"),
                          .package(url: "https://github.com/apple/swift-nio.git", from: "2.105.2"),
                          .package(url: "https://github.com/jollyjinx/JLog", .upToNextMajor(from: "0.0.9")),
                          .package(url: "https://github.com/jollyjinx/hetzner-dyndns-cgi", .upToNextMajor(from: "2.1.1")),
                      ],
                      targets: [
                          .executableTarget(name: "unifi2mqtt",
                                            dependencies: [
                                                "UnifiLibrary",
                                                .product(name: "ArgumentParser", package: "swift-argument-parser"),
                                                .product(name: "MQTTNIO", package: "mqtt-nio"),
                                                .product(name: "NIOCore", package: "swift-nio"),
                                                .product(name: "JLog", package: "JLog"),
                                            ],
                                            swiftSettings: strictConcurrencySettings),
                          .executableTarget(name: "unifimqtt2dns",
                                            dependencies: [
                                                .product(name: "ArgumentParser", package: "swift-argument-parser"),
                                                .product(name: "HetznerDynDNS", package: "hetzner-dyndns-cgi"),
                                                .product(name: "MQTTNIO", package: "mqtt-nio"),
                                                .product(name: "JLog", package: "JLog"),
                                            ],
                                            swiftSettings: strictConcurrencySettings),
                          .target(name: "UnifiLibrary",
                                  dependencies: [
                                      .product(name: "JLog", package: "JLog"),
                                      .product(name: "AsyncHTTPClient", package: "async-http-client"),
                                      .product(name: "NIOFoundationCompat", package: "swift-nio"),
                                  ],
                                  swiftSettings: strictConcurrencySettings),
                          .testTarget(name: "UnifiLibraryTests",
                                      dependencies: [
                                          "UnifiLibrary",
                                          .product(name: "JLog", package: "JLog"),
                                      ],
                                      resources: [
                                          .copy("Resources"),
                                      ],
                                      swiftSettings: strictConcurrencySettings),
                      ])
